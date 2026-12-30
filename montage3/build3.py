#!/usr/bin/env python3
"""Burn subtitles into the empty areas of each shot; nothing else is touched.

usage: build3.py SRC.mp4 OUT.mp4            full render (audio stream is copied)
       build3.py SRC.mp4 OUTDIR --stills T [T ...]   PNG previews
Blending happens directly on the source YUV planes, so pixels outside the text
never go through a colour conversion.
"""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 2560, 1440, 60
WHITE, GOLD = (255, 255, 255), (247, 200, 128)
BOLD, SCRIPT, PITCH = 104, 158, (112, 158)   # sizes; line step for plain / handwritten lines
IN, KEY_IN, OUT = 0.18, 0.28, 0.12
PAD = 90


def runs(line):
    """'a *b* c' -> [(text, is_key)]"""
    return [(t.strip(), i % 2 == 1) for i, t in enumerate(line.split("*")) if t.strip()]


def load():
    out = []
    for p in json.load(open(os.path.join(HERE, "subs.json"), encoding="utf-8"))["phrases"]:
        k = p.get("scale", 1)
        bold = ImageFont.truetype(f"{HERE}/../montage/fonts/Montserrat-Bold.ttf", round(BOLD * k))
        script = ImageFont.truetype(f"{HERE}/fonts/BadScript-Regular.ttf", round(SCRIPT * k))
        gap, y, items = round(30 * k), p["y"], []
        for i, line in enumerate(p["lines"]):
            rs = runs(line)
            if i:
                y += round(PITCH[any(key for _, key in rs)] * k)
                y += round(26 * k) if any(key for _, key in runs(p["lines"][i - 1])) else 0
            ws = [(script if key else bold).getlength(t) for t, key in rs]
            x = p["x"] - (sum(ws) + gap * (len(ws) - 1) if p["align"] == "R" else 0)
            for (t, key), w in zip(rs, ws):
                items.append((t, key, x, y, w))
                x += w + gap
        x0 = max(0, int(min(i[2] for i in items)) - PAD) // 2 * 2
        x1 = min(W, int(max(i[2] + i[4] for i in items)) + PAD) // 2 * 2
        y0 = max(0, items[0][3] - 170 - PAD) // 2 * 2
        y1 = min(H, items[-1][3] + 80 + PAD) // 2 * 2
        size, masks = (x1 - x0, y1 - y0), {}
        for key in (False, True):
            m = Image.new("L", size, 0)
            d = ImageDraw.Draw(m)
            for t, kk, x, y, w in items:
                if kk == key:                # thin handwriting gets a hairline stroke to stay readable on snow
                    d.text((x - x0, y - y0), t, font=script if key else bold, fill=255, anchor="ls", stroke_width=int(key))
            masks[key] = (m, shadow(m, key))
        out.append(dict(t0=p["in"], t1=p["out"], key=p["key"], box=(x0, y0, x1, y1), masks=masks))
    return out


def shadow(m, key):
    off = ImageChops.offset(m, 0, 4)
    gain = 2.2 if key else 1.2               # thin strokes lose more when blurred
    wide = off.filter(ImageFilter.GaussianBlur(24)).point(lambda v: min(255, int(v * gain)) * 150 // 255)
    tight = off.filter(ImageFilter.GaussianBlur(5)).point(lambda v: min(255, int(v * gain)) * 150 // 255)
    return ImageChops.screen(wide, tight)


ease = lambda x: 1 - (1 - min(1, max(0, x))) ** 3
_cache = [None, None]


def overlay(phrases, t):
    """(box, blended-in planes) at time t, or None"""
    p = next((p for p in phrases if p["t0"] <= t < p["t1"]), None)
    if not p:
        return None
    out = min(1, (p["t1"] - t) / OUT)
    k = {False: ease((t - p["t0"]) / IN), True: ease((t - p["key"]) / KEY_IN)}
    state = (id(p), out, k[False], k[True])
    if _cache[0] != state:
        size = p["masks"][False][0].size
        band = Image.new("RGBA", size, (0, 0, 0, 0))
        for layer in (1, 0):                 # shadows first, letters on top
            for key in (False, True):
                if k[key] <= 0:
                    continue
                m = p["masks"][key][layer]
                if key and k[key] < 1:       # handwriting comes into focus, as in the reference
                    m = m.filter(ImageFilter.GaussianBlur(14 * (1 - k[key])))
                im = Image.new("RGBA", size, ((8, 12, 24) if layer else GOLD if key else WHITE) + (0,))
                im.putalpha(m.point(lambda v: int(v * k[key] * out)))
                band.alpha_composite(im)
        _cache[:] = [state, (p["box"], to_yuv(band))]
    return _cache[1]


def to_yuv(band):
    a = np.asarray(band, np.float32)
    al, (r, g, b) = a[..., 3] / 255, np.moveaxis(a[..., :3], 2, 0)
    y = .2126 * r + .7152 * g + .0722 * b                          # BT.709 full range
    half = lambda v: v.reshape(v.shape[0] // 2, 2, v.shape[1] // 2, 2).mean((1, 3))
    return al, al * y, half(al), half(al * ((b - y) / 1.8556 + 128)), half(al * ((r - y) / 1.5748 + 128))


def blend(buf, ov):
    (x0, y0, x1, y1), (al, y, ah, cu, cv) = ov
    fr = np.frombuffer(buf, np.uint8).copy()
    n, c = W * H, W * H // 4

    def mix(plane, a, premul):
        plane[...] = np.clip(plane * (1 - a) + premul + .5, 0, 255).astype(np.uint8)
    mix(fr[:n].reshape(H, W)[y0:y1, x0:x1], al, y)
    half = np.s_[y0 // 2:y1 // 2, x0 // 2:x1 // 2]
    mix(fr[n:n + c].reshape(H // 2, W // 2)[half], ah, cu)
    mix(fr[n + c:].reshape(H // 2, W // 2)[half], ah, cv)
    return fr.tobytes()


RAW = ["-f", "rawvideo", "-pix_fmt", "yuvj420p", "-s", f"{W}x{H}", "-r", str(FPS)]
TAGS = ["-color_range", "pc", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]


def main():
    src, dst = sys.argv[1:3]
    phrases, size = load(), W * H * 3 // 2
    if "--stills" in sys.argv:
        for t in map(float, sys.argv[4:]):
            raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", src, "-frames:v", "1", "-f", "rawvideo",
                                  "-pix_fmt", "yuvj420p", "-"], capture_output=True, check=True).stdout
            ov = overlay(phrases, t)
            subprocess.run(["ffmpeg", "-v", "error", "-y", *RAW, *TAGS, "-i", "-", f"{dst}/s_{t:05.2f}.png"],
                           input=blend(raw, ov) if ov else raw, check=True)
        return
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-an", "-f", "rawvideo", "-pix_fmt", "yuvj420p", "-"],
                           stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", *RAW, *TAGS, "-i", "-", "-i", src, "-map", "0:v", "-map", "1:a",
                            "-c:a", "copy", "-c:v", "libx265", "-preset", "faster", "-crf", "17", "-tag:v", "hvc1",
                            "-x265-params", "log-level=error:range=full:colorprim=bt709:transfer=bt709:colormatrix=bt709",
                            "-pix_fmt", "yuvj420p", *TAGS, "-movflags", "+faststart", dst], stdin=subprocess.PIPE)
    i = 0
    while len(buf := dec.stdout.read(size)) == size:
        ov = overlay(phrases, i / FPS)
        enc.stdin.write(blend(buf, ov) if ov else buf)
        i += 1
    enc.stdin.close()
    assert enc.wait() == 0 and dec.wait() == 0
    print(i, "frames")


if __name__ == "__main__":
    main()
