#!/usr/bin/env python3
"""Montage 3: three milks. No colour grading: picture is only cropped / sped up / resized.
usage: python3 build3.py VIDEO.mp4 VOICE.m4a WORKDIR OUT.mp4 [--stills t1,t2,... | --audio-only]
"""
import json, os, subprocess, sys, wave, importlib.util
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image, ImageFilter, ImageFont, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "montage", "fonts")
W, H, FPS, SR = 1080, 1920, 30, 48000
SW, SH = 1440, 2560
WHITE, GOLD = (255, 255, 255), (255, 200, 112)

# ---- voice edit. text: "/" new line, "|" new block, *word* handwritten accent.
# one written word per recognised word; timing comes from words_*.json
INTRO = (0.35, 12.72, "сегодня я хочу / приготовить на | *альтернативном* / молоке / самые | классические / кофейные / *напитки* | "
         "~ ~ ~ ~ ~ ~ | для флэт уайта / я выбрал / *овсяное* | для капучино / будет *кокосовое* / молоко | и для латте / *фундучное* / молоко")
VO = [  # (src in, src out, gap before, text)
    (2.96, 9.50, .28, "начинаю / с флэт уайта / на *овсяном* | на нём / хорошо получаются / *базовые* рисунки | *сердечко* / разные / *тюльпаны*"),
    (9.95, 13.56, .12, "если только / начинаете рисовать / на *альтернативном* | я бы начал / *с* *таких*"),
    (13.98, 15.30, .18, "здесь у меня / *тюльпан*"),
    (15.93, 19.06, .50, "дальше / капучино / на *кокосовом* | тут уже можно / *усложнять*"),
    (22.42, 24.97, .15, "рисую *лебедя* / причём / перевёрнутого"),
    (25.47, 32.56, .20, "мелких деталей / *много* | крылья / шея / голова | но молоко / держит *форму* | и линии / остаются / *чёткими*"),
    (34.03, 34.92, .50, "и *последний*"),
    (35.62, 40.20, .10, "латте / на *фундучном* | здесь можно / делать уже более | *профессиональные* / рисунки"),
    (40.63, 43.63, .15, "я выбрал *розу* | это один из / *сложных* / рисунков"),
    (44.37, 47.87, .18, "в ней сразу / несколько / элементов | *тюльпан* / *розетта* / и *пуринг*"),
    (48.52, 52.42, .18, "и всё это / надо успеть / в *одной* чашке | пока пена / не *загустела*"),
    (55.73, 65.46, 2.30, "теперь / *по* *вкусу* | я сам больше / пью на обычном | но эти три / мне *зашли* | "
        "*химозного* / привкуса нет | не *приторно* | *маслянистого* / послевкусия / тоже нет"),
    (65.88, 69.90, .22, "так что если / пьёте на / альтернативном | можете взять / *любое* / из трёх"),
]
TAIL = 1.3
START = []
_t = INTRO[1] - INTRO[0]
INTRO_END = _t
for a, b, g, _ in VO:
    _t += g
    START.append(_t)
    _t += b - a
VEND, DUR = _t, _t + TAIL
S_FW, S_CAP, S_LAT = INTRO_END, START[3] - .15, START[6] - .15
S_CUPS = START[10] + VO[10][1] - VO[10][0] + .05
S_TASTE, S_LAST = START[11] - .12, START[12] - .08


def sec(t0, t1, rows):
    return [(t0 + (t1 - t0) * f0, t0 + (t1 - t0) * f1, *r) for f0, f1, *r in rows]


# (out0, out1, src0, src1, zoom0, zoom1, anchor x, anchor y); speed follows from the numbers
SHOTS = [(0, 4.30, .35, 4.65, 1.0, 1.10, .45, .42),
         (4.30, 6.48, None, None, 0, 0, 0, 0),                     # three columns
         (6.48, INTRO_END, 6.83, 12.72, 1.28, 1.34, .60, .47)]
SHOTS += sec(S_FW, S_CAP, [(0, .17, 14.1, 16.8, 1.0, 1.05, .6, .5), (.17, .38, 23, 28, 1.40, 1.48, .66, .52),
                           (.38, .76, 29.5, 36.9, 1.15, 1.32, .68, .50), (.76, 1, 37.4, 40.2, 1.55, 1.64, .70, .63)])
SHOTS += sec(S_CAP, S_LAT, [(0, .20, 41.7, 45.8, 1.0, 1.05, .6, .5), (.20, .40, 49, 53.5, 1.45, 1.52, .70, .45),
                            (.40, .80, 54.5, 65.8, 1.18, 1.36, .70, .42), (.80, 1, 66.3, 69.3, 1.60, 1.60, .72, .46)])
SHOTS += sec(S_LAT, S_CUPS, [(0, .12, 72, 75, 1.0, 1.05, .6, .5), (.12, .30, 85, 91, 1.40, 1.48, .62, .50),
                             (.30, .57, 92, 103.5, 1.15, 1.30, .64, .47), (.57, .86, 104, 117.4, 1.55, 1.68, .62, .46),
                             (.86, 1, 117.9, 119.2, 1.55, 1.60, .66, .52)])
SHOTS += [(S_CUPS, S_TASTE, 121.1, 124.3, 1.12, 1.32, .55, .74)]
SHOTS += sec(S_TASTE, S_LAST, [(0, .38, 125.3, 130.0, 1.0, 1.08, .55, .45), (.38, .68, 133.4, 137.4, 1.32, 1.38, .5, .42),
                               (.68, 1, 141.4, 145.4, 1.12, 1.20, .55, .45)])
SHOTS += [(S_LAST, DUR, 121.05, 124.4, 1.32, 1.10, .57, .74)]
COLS = [(34.0, .69), (62.5, .69), (112.0, .63)]
COL_T = [4.30, 4.95, 5.75]                                          # columns enter with the drink names
WHIPS = [S_FW, S_CAP, S_LAT, S_TASTE]


def ease(x):
    x = min(1., max(0., x))
    return 1 - (1 - x) ** 3


# ---------------------------------------------------------------- text
F_W = ImageFont.truetype(os.path.join(FONTS, "Montserrat-Bold.ttf"), 64)
F_G = ImageFont.truetype(os.path.join(FONTS, "BadScript-Regular.ttf"), 92)
PAD = 40
LH = 92


def glyph(txt, gold, f=None):
    f = f or (F_G if gold else F_W)
    w = int(f.getlength(txt)) + 2
    im = Image.new("L", (w + 2 * PAD, 210), 0)
    ImageDraw.Draw(im).text((PAD, 130), txt, font=f, fill=255, anchor="ls",
                            stroke_width=1 if gold else 0, stroke_fill=255)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    for r, a in ((14, 1.0), (5, .85)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.putalpha(im.filter(ImageFilter.GaussianBlur(r)).point(lambda v, a=a: min(255, int(v * a * 1.25))))
        out.alpha_composite(sh)
    c = Image.new("RGBA", im.size, (GOLD if gold else WHITE) + (255,))
    c.putalpha(im)
    out.alpha_composite(c)
    return [out] + [out.filter(ImageFilter.GaussianBlur(r)) for r in (2, 5, 9)], w


def layout():
    wi = json.load(open(os.path.join(HERE, "words_intro.json"), encoding="utf-8"))
    wv = json.load(open(os.path.join(HERE, "words_vo.json"), encoding="utf-8"))
    segs = [(INTRO[0], INTRO[1], 0., INTRO[2], wi)] + [(a, b, s, t, wv) for (a, b, _, t), s in zip(VO, START)]
    words, starts = [], []
    for a, b, o, text, src in segs:
        ws = [w for w in src if a - .1 <= (w[1] + w[2]) / 2 <= b + .1]
        toks = [t for t in text.split() if t not in "/|"]
        assert len(toks) == len(ws), (text, len(toks), len(ws), ws)
        it = iter(ws)
        for blk in text.split("|"):
            first = None
            for li, line in enumerate(blk.split("/")):
                x = 0
                for tk in line.split():
                    w = next(it)
                    if tk == "~":
                        continue
                    gold = tk.startswith("*")
                    t0 = max(o, o + w[1] - a - .06)
                    if first is None:
                        first = len(starts); starts.append([t0, 0])
                    imgs, tw = glyph(tk.strip("*"), gold)
                    words.append(dict(imgs=imgs, x=x, li=li, t=t0, blk=first))
                    x += tw + 18
                    assert x < 960, line
                    starts[first][1] = o + w[2] - a
    ends = []
    for i, (s, e) in enumerate(starts):
        n = starts[i + 1][0] if i + 1 < len(starts) else 1e9
        ends.append(min(e + .55, n - .10))
    for w in words:
        w["end"] = ends[w["blk"]]
    return words


def text_y(t):
    if t < INTRO_END:
        return 170
    if t < S_TASTE:
        return 1290
    return 215 if t < S_LAST else 230


LABELS = [("флэт уайт", 0), ("капучино", 1), ("латте", 2)]
CUPS = [("тюльпан", .15), ("лебедь", .55), ("роза", .95)]


def put(fr, imgs, x, y, k):
    if k <= 0:
        return
    im = imgs[min(3, int((1 - k) * 4))]
    if k < 1:
        im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * k)))
    fr.alpha_composite(im, (max(0, int(x) - PAD), int(y) - 130 + 60))


class Text:
    def __init__(self):
        self.words = layout()
        self.lab = [glyph(t, True, F_G.font_variant(size=78)) for t, _ in LABELS]
        self.cup = [glyph(t, True) for t, _ in CUPS]

    def draw(self, fr, t):
        for w in self.words:
            if w["t"] <= t < w["end"]:
                k = ease((t - w["t"]) / .25) * min(1, (w["end"] - t) / .12)
                put(fr, w["imgs"], 80 + w["x"], text_y(w["t"]) + w["li"] * LH + (1 - k) * 10, k)
        if COL_T[0] <= t < 6.48:
            for (imgs, w), i, t0 in zip(self.lab, range(3), COL_T):
                put(fr, imgs, 360 * i + 180 - w / 2, 1180, ease((t - t0 - .12) / .25))
        if S_CUPS <= t < S_TASTE:
            for i, ((imgs, w), (_, d)) in enumerate(zip(self.cup, CUPS)):
                put(fr, imgs, 80 + i * 90, 250 + i * 105, ease((t - S_CUPS - d) / .25) * min(1, (S_TASTE - t) / .15))


# ---------------------------------------------------------------- picture
def reader(video, s0, speed, w, h, crop=""):
    vf = f"{crop}setpts=(PTS-STARTPTS)/{speed:.5f},fps={FPS},scale={w}:{h}:flags=bicubic:in_color_matrix=bt709:out_range=pc,format=rgb24"
    return subprocess.Popen(["ffmpeg", "-v", "fatal", "-nostdin", "-threads", "2", "-ss", f"{s0:.3f}", "-i", video, "-an", "-vf", vf,
                             "-f", "rawvideo", "-"], stdout=subprocess.PIPE)


def grab(p, w, h, last):
    b = p.stdout.read(w * h * 3)
    return Image.frombytes("RGB", (w, h), b) if len(b) == w * h * 3 else last


def crop(img, z, ax, ay):
    iw, ih = img.size
    cw, ch = iw / z, ih / z
    x = min(max(ax * iw - cw / 2, 0), iw - cw); y = min(max(ay * ih - ch / 2, 0), ih - ch)
    return img.resize((W, H), Image.BICUBIC, box=(x, y, x + cw, y + ch))


def whip(img, k):
    acc = np.asarray(img, np.float32)
    for i in range(1, 6):
        acc = acc + np.asarray(crop(img, 1 + .04 * i * k, .5, .5), np.float32)
    return Image.fromarray((acc / 6).astype(np.uint8))


def frames(video, shot, f0, f1, txt, only=None):
    a, b, s0, s1, z0, z1, ax, ay = shot
    tri = s0 is None
    if tri:
        ps = [reader(video, s, 1.0, 360, H, f"crop=480:2560:{int(min(max(x * SW - 240, 0), SW - 480))}:0,") for s, x in COLS]
        last = [None] * 3
    else:
        ps = [reader(video, s0, (s1 - s0) / (b - a), SW, SH)]
        last = [None]
    dims = (360, H) if tri else (SW, SH)
    for f in range(f0, f1):
        t = (f + .5) / FPS
        last = [grab(p, *dims, l) for p, l in zip(ps, last)]
        if only is not None and f not in only:
            continue
        if tri:
            img = Image.new("RGB", (W, H))
            for i, (l, t0) in enumerate(zip(last, COL_T)):
                k = ease((t - t0) / .35) if i else 1
                img.paste(l, (360 * i, int((1 - k) * H * (1 if i % 2 else -1))))
        else:
            u = (t - a) / (b - a)
            img = crop(last[0], z0 + (z1 - z0) * u, ax, ay)
        for T in WHIPS:
            if abs(t - T) < .12:
                img = whip(img, 1 - abs(t - T) / .12)
        fr = img.convert("RGBA")
        txt.draw(fr, t)
        yield f, fr.convert("RGB")
    for p in ps:
        p.stdout.close(); p.kill(); p.wait()


# ---------------------------------------------------------------- audio
def load(cmd):
    r = subprocess.run(["ffmpeg", "-v", "error"] + cmd + ["-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], stdout=subprocess.PIPE, check=True)
    return np.frombuffer(r.stdout, np.float32).astype(float)


def fconv(x, k):
    h = np.hanning(k); h /= h.sum()
    m = len(x) + k
    return np.fft.irfft(np.fft.rfft(x, m) * np.fft.rfft(h, m), m)[k // 2:k // 2 + len(x)]


def level(x, target=.15, win=.45, rng=2.2):
    """slow speech leveller: rides loudness inside phrases, never lifts pauses"""
    k = int(win * SR)
    e = np.sqrt(np.maximum(fconv(np.pad(x ** 2, (k, k), "edge"), k)[k:-k], 0))
    ref = np.sqrt(np.mean(e[e > np.percentile(e, 90) * .2] ** 2))
    g = np.clip(ref / np.maximum(e, 1e-6), 1 / 3.5, rng)
    g = np.where(e < ref * .2, 1.0, g) ** .8
    g = fconv(np.pad(g, (k, k), "edge"), k)[k:-k]
    return x * g * target / ref


def audio(video, voice, work):
    spec = importlib.util.spec_from_file_location("b2", os.path.join(HERE, "..", "montage2", "build2.py"))
    b2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(b2)
    tone = ("equalizer=f=260:t=q:w=1:g=-2.5,equalizer=f=3200:t=q:w=1:g=3,equalizer=f=6000:t=q:w=1:g=2.5,"
            "acompressor=threshold=-24dB:ratio=3:attack=6:release=140:makeup=2,deesser=i=0.3")
    cam = load(["-t", "13", "-i", video, "-vn", "-af", "highpass=f=95:p=2,highpass=f=95:p=2,afftdn=nr=16:nf=-50:tn=1," + tone])
    vo = load(["-i", voice, "-af", "volume=12dB,highpass=f=75,afftdn=nr=14:nf=-52:tn=1," + tone])
    cam, vo = level(cam), level(vo)
    n = int(DUR * SR)
    v = np.zeros(n + SR)
    for x, a, b, o in [(cam, INTRO[0], INTRO[1], 0.)] + [(vo, a, b, s) for (a, b, _, _), s in zip(VO, START)]:
        y = x[int(a * SR):int(b * SR)].copy()
        k = int(.02 * SR); y[:k] *= np.linspace(0, 1, k); y[-2 * k:] *= np.linspace(1, 0, 2 * k)
        v[int(o * SR):int(o * SR) + len(y)] += y
    v = v[:n]
    env = np.convolve(np.abs(v), np.ones(4800) / 4800, "same")
    env = np.convolve((env > .008).astype(float), np.ones(14400) / 14400, "same")
    bar = 4 * 60 / 86                                                # whole bars: b2.music overruns its buffer otherwise
    m = b2.music(bar * (int(DUR / bar) + 1))[:n]
    fo = int(1.6 * SR); m[-fo:] *= np.linspace(1, 0, fo)
    bed = m * 10 ** (-15 / 20) * (1 - .62 * env)         # ducks under the voice
    fx = np.zeros(n + 2 * SR)
    wh = b2.whoosh()
    for T in WHIPS + COL_T[1:]:
        i = int((T - .40) * SR); fx[i:i + len(wh)] += .13 * wh
    mix = v + bed + fx[:n]
    p = os.path.join(work, "mix3.wav"); raw = os.path.join(work, "pre3.wav")
    for path, sig in ((raw, mix), (os.path.join(work, "voice3.wav"), v)):
        with wave.open(path, "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
            s = (np.clip(sig * .7, -1, 1) * 32767).astype("<i2"); w.writeframes(np.stack([s, s], 1).tobytes())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-af", "volume=3.1dB,alimiter=limit=0.89:level=0", "-ar", str(SR), p], check=True)
    return p


def main():
    video, voice, work, out = sys.argv[1:5]
    os.makedirs(work, exist_ok=True)
    txt = Text()
    print("duration %.2f" % DUR, "sections", [round(x, 2) for x in (S_FW, S_CAP, S_LAT, S_CUPS, S_TASTE, S_LAST)])
    N = int(round(DUR * FPS))
    cuts = [round(s[0] * FPS) for s in SHOTS] + [N]
    only = None
    if "--stills" in sys.argv:
        only = {int(float(x) * FPS) for x in sys.argv[sys.argv.index("--stills") + 1].split(",")}

    def job(i):
        fs = [f for f in only if cuts[i] <= f < cuts[i + 1]] if only is not None else None
        if fs is not None:
            if fs:
                for f, im in frames(video, SHOTS[i], cuts[i], max(fs) + 1, txt, only):
                    im.save(os.path.join(work, f"still_{f:05d}.png"))
            return
        subprocess.run([sys.executable, __file__, *sys.argv[1:5], "--shot", str(i)], check=True)

    if "--shot" in sys.argv:
        i = int(sys.argv[-1])
        e = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                              "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-threads", "2", "-preset", "fast", "-crf", "17",
                              "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
                              os.path.join(work, f"shot_{i:02d}.mp4")], stdin=subprocess.PIPE)
        for _, im in frames(video, SHOTS[i], cuts[i], cuts[i + 1], txt):
            e.stdin.write(im.tobytes())
        e.stdin.close(); sys.exit(e.wait())
    with ThreadPoolExecutor(4) as ex:
        fa = None if only is not None else ex.submit(audio, video, voice, work)
        if "--audio-only" not in sys.argv:                           # reuse rendered shots
            list(ex.map(job, range(len(SHOTS))))
    if only is not None:
        return
    lst = os.path.join(work, "list.txt")
    open(lst, "w").write("".join(f"file 'shot_{i:02d}.mp4'\n" for i in range(len(SHOTS))))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", lst, "-i", fa.result(), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-t", f"{DUR:.3f}", out], check=True)


if __name__ == "__main__":
    main()
