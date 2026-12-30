#!/usr/bin/env python3
"""Burn animated subtitles into a video; nothing else is touched.

usage: build3.py SRC.mp4 OUT.mp4            full render (audio stream is copied)
       build3.py SRC.mp4 OUTDIR --stills T [T ...]   PNG previews
Blending happens directly on the source YUV planes, so pixels outside the text
never go through a colour conversion.
"""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "../montage/fonts")
W, H, FPS = 2560, 1440, 60
Y0, Y1 = 1000, 1440                      # only this band can contain text
BASE = {2: (1168, 1296), 1: (1262,)}     # baselines for two / one line phrases
WHITE, ACCENT = (255, 255, 255), (255, 208, 84)
FONT = {"S": ImageFont.truetype(f"{FONTS}/Montserrat-SemiBold.ttf", 74),
        "L": ImageFont.truetype(f"{FONTS}/Montserrat-Bold.ttf", 124)}
IN, OUT, LEAD, HOLD = 0.20, 0.07, 0.04, 0.35
PAD = 70


def sprite(txt, kind, color):
    f = FONT[kind]
    size = (int(f.getlength(txt)) + 2 * PAD, f.size * 2 + 2 * PAD)
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).text((PAD, PAD + f.size), txt, font=f, fill=255, anchor="ls")
    off = ImageChops.offset(m, 0, 4)
    wide = off.filter(ImageFilter.GaussianBlur(20)).point(lambda v: min(255, int(v * 1.1)) * 150 // 255)
    tight = off.filter(ImageFilter.GaussianBlur(5)).point(lambda v: v * 150 // 255)
    sh = ImageChops.screen(wide, tight)

    def layers(r):
        g = m.filter(ImageFilter.GaussianBlur(r)) if r else m
        t = Image.new("RGBA", size, color + (0,)); t.putalpha(g)
        s = Image.new("RGBA", size, (8, 12, 24, 0)); s.putalpha(sh)
        return s, t
    return [layers(r) for r in (0, 3, 6, 10)]


def load():
    ph = json.load(open(os.path.join(HERE, "subs.json"), encoding="utf-8"))
    out = []
    for i, p in enumerate(ph):
        words = []
        for (kind, ws, *acc), y in zip(p["lines"], BASE[len(p["lines"])]):
            f = FONT[kind]
            x = (W - f.getlength(" ".join(w for w, _ in ws))) / 2
            assert x > 120, ws
            for w, t in ws:
                words.append(dict(t=max(0, t - LEAD), x=round(x) - PAD, y=y - PAD - f.size - Y0,
                                  img=sprite(w, kind, ACCENT if acc else WHITE)))
                x += f.getlength(w + " ")
        out.append(dict(words=words, end=p["end"] + HOLD))
    for a, b in zip(out, out[1:]):       # clear the screen before the next phrase starts
        a["end"] = min(a["end"], min(w["t"] for w in b["words"]))
    return out


def fade(im, k):
    if k >= 1:
        return im
    im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * k))); return im


_cache = [None, None]
def overlay(phrases, t):
    """(alpha, RGB) of the text band at time t, or None"""
    for p in phrases:
        if p["words"][0]["t"] <= t < p["end"]:
            break
    else:
        return None
    out = min(1, (p["end"] - t) / OUT)
    ks = [min(1, (t - w["t"]) / IN) for w in p["words"]]
    key = (id(p), out, tuple(max(0, k) for k in ks))
    if _cache[0] == key:
        return _cache[1]
    band = Image.new("RGBA", (W, Y1 - Y0), (0, 0, 0, 0))
    for layer in (0, 1):                 # all shadows below all letters
        for w, k in zip(p["words"], ks):
            if k <= 0:
                continue
            e = 1 - (1 - k) ** 3
            im = w["img"][0 if k >= 1 else min(3, int((1 - e) * 4))][layer]
            band.alpha_composite(fade(im, e * out), (w["x"], w["y"] + round((1 - e) * 22)))
    _cache[:] = [key, to_yuv(band)]
    return _cache[1]


def to_yuv(band):
    a = np.asarray(band, np.float32)
    al, (r, g, b) = a[..., 3] / 255, np.moveaxis(a[..., :3], 2, 0)
    y = .2126 * r + .7152 * g + .0722 * b                          # BT.709 full range
    half = lambda v: v.reshape(v.shape[0] // 2, 2, W // 2, 2).mean((1, 3))
    ah = half(al)
    cu = half(al * ((b - y) / 1.8556 + 128)); cv = half(al * ((r - y) / 1.5748 + 128))
    return al, al * y, ah, cu, cv


def blend(buf, ov):
    al, y, ah, cu, cv = ov
    fr = np.frombuffer(buf, np.uint8).copy()
    n, c = W * H, W * H // 4
    def mix(plane, a, premul):
        plane[...] = np.clip(plane * (1 - a) + premul + .5, 0, 255).astype(np.uint8)
    mix(fr[:n].reshape(H, W)[Y0:Y1], al, y)
    mix(fr[n:n + c].reshape(H // 2, W // 2)[Y0 // 2:Y1 // 2], ah, cu)
    mix(fr[n + c:].reshape(H // 2, W // 2)[Y0 // 2:Y1 // 2], ah, cv)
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
