#!/usr/bin/env python3
"""Рилс «Бариста, к вам обращение»: один дубль, муар -> цветокор -> субтитры, очищенный голос.
usage: build3.py SRC.mov WORKDIR OUT.mp4 [--stills t1,t2 | --audio-only]      (t — время исходника)
WORKDIR: seg.tflite (MediaPipe selfie_multiclass_256x256); DEEP_FILTER — путь к бинарнику deep-filter 0.5.6.
Нужны: ffmpeg, numpy, pillow, opencv-python-headless, ai-edge-litert."""
import json, os, subprocess, sys, wave
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import grade
HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, SR, NP = 1080, 1920, 30, 48000, 4
J = json.load(open(f"{HERE}/subs.json", encoding="utf-8"))
T0, T1 = J["start"], J["end"]
NF = int((T1 - T0) * FPS)
WHITE, GOLD, PAD, LH = (255, 255, 255), (255, 200, 112), 60, 98
ease = lambda x: 1 - (1 - min(1., max(0., x))) ** 3


# ---- муар: на футболке цветность усредняется, яркость (фактура ткани) не трогается
class Demoire:
    def __init__(s, work):
        from ai_edge_litert.interpreter import Interpreter
        s.i = Interpreter(model_path=f"{work}/seg.tflite", num_threads=1); s.i.allocate_tensors()
        s.a, s.o = s.i.get_input_details()[0]["index"], s.i.get_output_details()[0]["index"]

    def __call__(s, x, t):
        """x float32 RGB 0..1"""
        k = grade.ss(t, 1.1, 1.7)
        if k <= 0: return x
        s.i.set_tensor(s.a, cv2.resize(x, (256, 256), interpolation=cv2.INTER_AREA)[None]); s.i.invoke()
        p = s.i.get_tensor(s.o)[0]; p = np.exp(p - p.max(-1, keepdims=True)) if p.min() < 0 or p.max() > 1.01 else p
        m = cv2.resize(p[..., 4] / p.sum(-1), (W, H), interpolation=cv2.INTER_CUBIC)
        ycc = cv2.cvtColor(x, cv2.COLOR_RGB2YCrCb); y = ycc[..., 0]
        ys = cv2.GaussianBlur(y, (0, 0), 3)
        m = grade.ss(m, .55, .95) * grade.ss(ys, .17, .27)                  # без чёрных рукавов
        q = ycc[..., 1:] - .5
        sm = lambda v: cv2.GaussianBlur(cv2.resize(v, (W // 8, H // 8), interpolation=cv2.INTER_AREA), (0, 0), 9)
        n = sm((q * m[..., None] / (y[..., None] + .08)).astype(np.float32)) / (sm(m.astype(np.float32))[..., None] + 1e-4)
        c = cv2.resize(n, (W, H)) * (y[..., None] + .08)
        d = cv2.GaussianBlur(q - c, (0, 0), 1.5)                            # жёлтый принт сохраняет свой цвет
        logo = grade.ss(-d[..., 1], .035, .06) * (1 - grade.ss(d[..., 0], .012, .03))
        m = m * (1 - cv2.GaussianBlur(logo.astype(np.float32), (0, 0), 2))
        ycc[..., 1:] = .5 + q + (c - q) * (m * k)[..., None]
        return np.clip(cv2.cvtColor(ycc, cv2.COLOR_YCrCb2RGB), 0, 1)


# ---- субтитры
def glyph(txt, gold, k):
    f = ImageFont.truetype(f"{HERE}/fonts/BadScript-Regular.ttf", round(104 * k)) if gold else \
        ImageFont.truetype(f"{HERE}/../montage/fonts/Montserrat-Bold.ttf", round(70 * k))
    w = f.getlength(txt)
    im = Image.new("L", (int(w) + 2 * PAD, 280), 0)
    ImageDraw.Draw(im).text((PAD, 170), txt, font=f, fill=255, anchor="ls", stroke_width=int(gold))
    out = Image.new("RGBA", im.size, (28, 18, 10, 0))
    for r, a in ((18, 1.0), (5, .8)):
        sh = Image.new("RGBA", im.size, (28, 18, 10, 0))
        sh.putalpha(im.filter(ImageFilter.GaussianBlur(r)).point(lambda v: min(255, int(v * a * (1.9 if gold else 1.1)))))
        out.alpha_composite(sh)
    c = Image.new("RGBA", im.size, (GOLD if gold else WHITE) + (0,)); c.putalpha(im); out.alpha_composite(c)
    a = np.asarray(out, np.float32).copy(); a[..., :3] *= a[..., 3:] / 255      # premultiplied: размытие без каймы
    return [a] + [cv2.GaussianBlur(a, (0, 0), r) for r in (1.5, 3, 5, 8)], w


def layout():
    ws = []
    for b in J["blocks"]:
        ts, k = iter(b["t"]), b.get("size", 1)
        for li, line in enumerate(b["text"].split("/")):
            x, y = 80, b["y"] + li * LH + (18 if li and line.split()[0][0] == "*" else 0)
            for tk in line.split():
                g = tk.startswith("*"); im, w = glyph(tk.strip("*"), g, k)
                ws.append(dict(im=im, x=x, y=y, t=next(ts), end=b["end"])); x += w + 20 * k
            assert x < 1020, line
        assert next(ts, None) is None, b["text"]
    return ws


def draw(fr, ws, t):
    for w in ws:
        if w["t"] <= t < w["end"]:
            k = ease((t - w["t"] + .02) / .26) * min(1, (w["end"] - t) / .14)
            i = (1 - ease((t - w["t"] + .02) / .26)) * 4; i0 = int(i); i1 = min(4, i0 + 1)
            a = (w["im"][i0] * (1 - i + i0) + w["im"][i1] * (i - i0)) * k
            x, y = int(w["x"]) - PAD, int(round(w["y"] - 170 + (1 - k) * 8)); h, ww = a.shape[:2]
            xs = max(0, -x); xe = min(ww, W - x); a = a[:, xs:xe]
            r = fr[y:y + h, x + xs:x + xe]
            r[...] = np.clip(r * (1 - a[..., 3:] / 255) + a[..., :3] + .5, 0, 255).astype(np.uint8)


# ---- кадры
def decode(src, t, n):
    return subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "2", "-ss", f"{t:.4f}", "-i", src, "-an", "-vf",
                             f"fps={FPS},scale={W}:{H}:flags=area:in_color_matrix=bt709:out_range=pc,format=rgb48le", "-frames:v", str(n),
                             "-f", "rawvideo", "-"], stdout=subprocess.PIPE)


def frames(src, work, f0, n, text=True, raw=False):
    cv2.setNumThreads(1)
    dm, ws, rng = Demoire(work), layout(), np.random.default_rng(f0)
    lut = np.loadtxt(f"{work}/look.cube", skiprows=1, dtype=np.float32).reshape(49, 49, 49, 3)
    p = decode(src, T0 + f0 / FPS, n)
    for f in range(f0, f0 + n):
        b = p.stdout.read(W * H * 6)
        if len(b) < W * H * 6: raise RuntimeError(f"нет кадра {f}")
        t = T0 + f / FPS
        x = np.frombuffer(b, "<u2").reshape(H, W, 3).astype(np.float32) / 65535
        if raw: yield f, (x * 255).astype(np.uint8); continue
        o = grade.finish(apply_lut(dm(x, t), lut), rng)
        if text: draw(o, ws, t)
        yield f, o
    p.stdout.close(); p.wait()


def apply_lut(x, lut):
    """тетраэдральная интерполяция через ffmpeg-независимый numpy"""
    n = lut.shape[0]; v = x.reshape(-1, 3) * (n - 1)
    i = np.minimum(v.astype(np.int32), n - 2); d = v - i
    L = lut.reshape(-1, 3); st = np.array([1, n, n * n], np.int32)
    base = i @ st; o = np.argsort(-d, 1); ds = np.take_along_axis(d, o, 1); s = st[o]
    i1 = base + s[:, 0]; i2 = i1 + s[:, 1]
    r = L[base] * (1 - ds[:, :1]) + L[i1] * (ds[:, :1] - ds[:, 1:2]) + L[i2] * (ds[:, 1:2] - ds[:, 2:]) + L[base + 1 + n + n * n] * ds[:, 2:]
    return r.reshape(x.shape)


# ---- звук: DeepFilterNet 3 + капля живого фона, чтобы паузы не проваливались в тишину
def audio(src, work):
    raw, d = f"{work}/voice.wav", f"{work}/dfo"
    os.makedirs(d, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", str(SR), "-af", "volume=10dB", raw], check=True)
    subprocess.run([os.environ.get("DEEP_FILTER", "deep-filter"), "-D", "-o", d, raw], check=True, stdout=subprocess.DEVNULL)
    L = T1 - T0
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{d}/voice.wav", "-i", raw, "-filter_complex",
        "[0]highpass=f=80,equalizer=f=280:t=q:w=1:g=-2,equalizer=f=3200:t=q:w=1:g=2.5,acompressor=threshold=-32dB:ratio=2.5:attack=8:release=160:makeup=2[v];"
        "[1]highpass=f=120,lowpass=f=6000,volume=-20dB[r];[v][r]amix=2:normalize=0,"
        f"atrim={T0}:{T1},asetpts=PTS-STARTPTS[m]", "-map", "[m]", f"{work}/pre.wav"], check=True)
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", f"{work}/pre.wav", "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    g = -15 - float(r.rsplit("I:", 1)[1].split()[0])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{work}/pre.wav", "-af",
        f"volume={g:.2f}dB,aresample=192000,alimiter=limit=0.80:level=0:attack=3:release=60,aresample={SR},afade=t=in:d=0.15,afade=t=out:st={L - .3:.3f}:d=0.3,aformat=channel_layouts=stereo",
        f"{work}/mix.wav"], check=True)


def main():
    src, work, out = sys.argv[1:4]
    if "--part" in sys.argv:
        i = int(sys.argv[-1]); a, b = NF * i // NP, NF * (i + 1) // NP
        e = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-threads", "2", "-preset", "medium", "-crf", "16",
            "-maxrate", "25M", "-bufsize", "40M", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
            f"{work}/part{i}.mp4"], stdin=subprocess.PIPE)
        for _, o in frames(src, work, a, b - a): e.stdin.write(o.tobytes())
        e.stdin.close(); sys.exit(e.wait())
    grade.write_cube(f"{work}/look.cube")
    if "--stills" in sys.argv:
        for t in map(float, sys.argv[-1].split(",")):
            f = round((t - T0) * FPS)
            a = [next(frames(src, work, f, 1, raw=r))[1] for r in (True, False)]
            Image.fromarray(np.hstack(a)).save(f"{work}/still_{t:05.2f}.png")
        return
    if "--audio-only" not in sys.argv:
        ps = [subprocess.Popen([sys.executable, __file__, src, work, out, "--part", str(i)]) for i in range(NP)]
        audio(src, work)
        assert not any([p.wait() for p in ps])
    else: audio(src, work)
    open(f"{work}/parts.txt", "w").write("".join(f"file 'part{i}.mp4'\n" for i in range(NP)))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{work}/parts.txt", "-i", f"{work}/mix.wav", "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)


if __name__ == "__main__":
    main()
