#!/usr/bin/env python3
"""Монтаж 5: аниме-ролик под озвучку. python3 build5.py SCENES_DIR VOICE.mp3 WORKDIR OUT.mp4
SCENES_DIR: картинки scenes.py; модели (REALESRGAN anime 6B x4, Depth-Anything v2 small) — WORKDIR/up.onnx, depth.onnx"""
import math, os, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["EDL"] = "../montage5/edl.json"; sys.path.insert(0, os.path.join(HERE, "..", "montage3"))
import build3 as B
W, H, FPS, NF, DUR = B.W, B.H, B.FPS, B.NF, B.DUR
CW, CH = 1188, 2112                                         # запас 10% под движение камеры
SC, VOICE, WK, OUT = sys.argv[1:5]
# начало, картинка, камера (zoom0, zoom1, dx, dy), эффект
SHOTS = [
 (0.00, "T1", (1.02, 1.12, 0, 0), "talk"), (1.60, "02phone", (1.0, 1.08, 0, -10), "bubbles"), (4.40, "03steppe", (1.10, 1.0, 26, 0), "dust"),
 (6.72, "04crowd", (1.0, 1.09, -20, 0), "dust"), (9.90, "05airport", (1.0, 1.10, 24, 0), ""), (12.60, "06stage", (1.10, 1.0, 0, 14), "steam:.62,.60"),
 (13.98, "07uz", (1.0, 1.09, 18, 0), "title:УЗБЕКИСТАН"), (15.50, "08kg", (1.09, 1.0, -18, 0), "title:КЫРГЫЗСТАН"), (16.54, "09msk", (1.0, 1.09, 0, 0), "snow+title:МОСКВА"),
 (18.10, "10after", (1.09, 1.0, 0, 10), "confetti"), (20.40, "11reach", (1.0, 1.12, 0, -20), "hearts"), (22.08, "T2", (1.0, 1.08, 0, 0), "talk"),
 (24.08, "12friends", (1.09, 1.0, 22, 0), "dust"), (26.32, "13plan", (1.0, 1.08, 0, 14), "steam:.2,.6"), (28.12, "T3", (1.0, 1.08, 0, 0), "talk"),
 (30.72, "14latte", (1.0, 1.14, 0, 0), "steam:.5,.45"), (33.40, "T1", (1.12, 1.02, 0, 0), "talk"), (35.20, "15stay", (1.0, 1.09, 0, 0), "dust"),
 (37.00, "16shy", (1.0, 1.08, -14, 0), ""), (39.47, "17study", (1.09, 1.0, 16, 0), "dust"), (41.38, "18shop", (1.0, 1.10, -26, 0), "dust"),
 (43.10, "19champ", (1.12, 1.0, 0, 0), "beams"), (44.98, "20speak", (1.0, 1.09, 18, 0), "beams"), (46.90, "21tools", (1.0, 1.12, 0, 0), "steam:.5,.3"),
 (48.45, "22what", (1.0, 1.08, 0, 0), "question"), (50.42, "T3", (1.10, 1.0, 0, 0), "talk"), (53.66, "23cup", (1.0, 1.10, 0, 0), "steam:.5,.55+hearts2"),
]
CAPY = {"14latte": 1560, "11reach": 1560, "23cup": 1100}      # где субтитр закрыл бы главное
B.SHADOW = [(4, 14, 1.0), (3, 7, 1.0), (2, 3, .95)]             # светлая футболка: тень плотнее
GFX = lambda s: ImageFont.truetype(os.path.join(HERE, "..", "montage", "fonts", "Montserrat-Bold.ttf"), s)
SM = lambda x: x * x * (3 - 2 * x)
cl = lambda x: max(0.0, min(1.0, x))
def back(x): x = cl(x) - 1; return 1 + 2.7 * x ** 3 + 1.7 * x * x      # появление с отскоком

# ------------------------------------------------------------ подготовка картинок
def names():
    n = []
    for _, k, _, fx in SHOTS:
        for s in ((k, k + "h", k + "o", k + "b") if fx == "talk" else (k,)):
            if s not in n and os.path.exists(f"{SC}/{s}.png"): n.append(s)
    return n
def prep():
    import onnxruntime as o
    up, de = o.InferenceSession(f"{WK}/up.onnx"), o.InferenceSession(f"{WK}/depth.onnx")
    for k in names():
        src, u, d = f"{SC}/{k}.png", f"{WK}/{k}_u.png", f"{WK}/{k}_d.png"
        if os.path.exists(u) and os.path.getmtime(u) > os.path.getmtime(src): continue
        im = cv2.imread(src)[..., ::-1].astype("f4") / 255; h, w = im.shape[:2]; out = np.zeros((h * 4, w * 4, 3), "f4")
        for y in range(0, h, 304):
            for x in range(0, w, 256):
                y0, x0, y1, x1 = max(0, y - 12), max(0, x - 12), min(h, y + 316), min(w, x + 268)
                r = up.run(None, {up.get_inputs()[0].name: im[y0:y1, x0:x1].transpose(2, 0, 1)[None]})[0][0].transpose(1, 2, 0)
                ye, xe = min(h, y + 304), min(w, x + 256)
                out[y * 4:ye * 4, x * 4:xe * 4] = r[(y - y0) * 4:(ye - y0) * 4, (x - x0) * 4:(xe - x0) * 4]
        big = (np.clip(out[..., ::-1], 0, 1) * 255).astype("u1"); s = max(CW / big.shape[1], CH / big.shape[0])
        big = cv2.resize(big, (round(big.shape[1] * s), round(big.shape[0] * s)), interpolation=cv2.INTER_AREA)
        oy, ox = (big.shape[0] - CH) // 2, (big.shape[1] - CW) // 2; big = big[oy:oy + CH, ox:ox + CW]
        x = cv2.resize(cv2.imread(src), (392, 700))[..., ::-1].astype("f4") / 255
        x = ((x - [.485, .456, .406]) / [.229, .224, .225]).astype("f4").transpose(2, 0, 1)[None]
        z = de.run(None, {"pixel_values": x})[0][0]; z = (z - np.percentile(z, 2)) / (np.percentile(z, 98) - np.percentile(z, 2))
        z = cv2.GaussianBlur(cv2.dilate(np.clip(z, 0, 1).astype("f4"), np.ones((9, 9))), (0, 0), 7)
        cv2.imwrite(d, (cv2.resize(z, (CW, CH)) * 255).astype("u1")); cv2.imwrite(u, big); print("prep", k, flush=True)

# ------------------------------------------------------------ рот по громкости голоса, 12 положений в секунду
def mouth():
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", VOICE, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, check=True).stdout, "<f4")
    n = int(DUR * 12) + 1; r = [np.sqrt(np.mean(x[int(i / 12 * 16000):int((i + 1) / 12 * 16000)] ** 2)) if (i + .5) / 12 * 16000 < len(x) else 0 for i in range(n)]
    r = np.array(r) / np.percentile(r, 92); m = [0 if v < .16 else 1 if v < .55 else 2 for v in r]
    for i in range(2, n):                                   # не держать один и тот же открытый рот
        if m[i] == m[i - 1] == m[i - 2] == 2: m[i] = 1
    return m

def variant(base, other):
    """отличия варианта только там, где он правда отличается (рот или глаза)"""
    d = cv2.absdiff(base, other).max(2); d = cv2.GaussianBlur(d, (0, 0), 6); return d

def text_pop(s, size, col=(255, 236, 200), edge=(92, 44, 22)):
    f = GFX(size); w = int(f.getlength(s)) + 90; h = int(size * 1.9); im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    a = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ImageDraw.Draw(a).text((w / 2, h / 2 + 14), s, font=f, anchor="mm", fill=(20, 10, 5, 190), stroke_width=12, stroke_fill=(20, 10, 5, 190))
    im.alpha_composite(a.filter(ImageFilter.GaussianBlur(10))); d = ImageDraw.Draw(im)
    for k in range(9, 0, -1): d.text((w / 2, h / 2 + k), s, font=f, anchor="mm", fill=edge, stroke_width=7, stroke_fill=edge)
    d.text((w / 2, h / 2), s, font=f, anchor="mm", fill=col, stroke_width=7, stroke_fill=edge); return im
def bubble(s, left):
    f = GFX(50); w = int(f.getlength(s)) + 110; im = Image.new("RGBA", (w + 20, 210), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    x = 90 if left else w - 90; e = (40, 26, 20)
    d.polygon([(x - 26, 140), (x + 26, 140), (x + (44 if left else -44), 202)], fill=e); d.rounded_rectangle((6, 6, w, 150), 62, fill=(255, 250, 240), outline=e, width=7)
    d.polygon([(x - 17, 141), (x + 17, 141), (x + (36 if left else -36), 187)], fill=(255, 250, 240)); d.text((w / 2 + 3, 78), s, font=f, anchor="mm", fill=e); return im
def heart(s, c=(235, 62, 74)):
    k = 4; im = Image.new("RGBA", (s * k, s * k), (0, 0, 0, 0)); t = np.linspace(0, 2 * np.pi, 120)
    x, y = 16 * np.sin(t) ** 3, -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
    p = [(s * k / 2 + a * s * k / 38, s * k / 2 + b * s * k / 38) for a, b in zip(x, y)]
    d = ImageDraw.Draw(im); d.polygon(p, fill=c); d.line(p + [p[0], p[1]], fill=(110, 20, 32), width=k * max(2, s // 28), joint="curve"); return im.resize((s, s), Image.LANCZOS)
def put(fr, im, cx, cy, z=1.0, a=1.0, rot=0):
    if z < .03 or a < .02: return
    if rot: im = im.rotate(rot, Image.BICUBIC, expand=True)
    if z != 1: im = im.resize((max(1, int(im.width * z)), max(1, int(im.height * z))), Image.BILINEAR)
    if a < 1: im = im.copy(); im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    B.paste(fr, im, cx, cy)
def blobs(fr, pts, col):
    """мягкие светлые точки: (x, y, радиус, непрозрачность)"""
    m = np.zeros((H // 4, W // 4), "f4")
    for x, y, r, a in pts:
        l = np.zeros_like(m); cv2.circle(l, (int(x / 4), int(y / 4)), max(1, int(r / 4)), float(a), -1, cv2.LINE_AA); m = np.maximum(m, cv2.GaussianBlur(l, (0, 0), max(.6, r / 9)) if r > 20 else l)
    m = cv2.resize(m, (W, H))[..., None]; fr[:] = (fr * (1 - m) + np.array(col, "f4") * m).astype("u1")

ICON = {}
def fx(fr, kind, t, d, si):
    rng = np.random.default_rng(si * 7 + 1)
    for k in filter(None, kind.split("+")):
        k, _, arg = k.partition(":")
        if k == "dust": blobs(fr, [((x * W + 40 * math.sin(t * .8 + p)) % W, (y * H - t * 34 * v) % H, 5 + 5 * v, .35 + .3 * math.sin(t * 2 + p)) for x, y, v, p in zip(rng.random(16), rng.random(16), rng.random(16) + .3, rng.random(16) * 6)], (190, 232, 255))
        if k == "snow":
            blobs(fr, [((x * W + 50 * math.sin(t * 1.2 + p) - 40 * t) % W, (y * H + t * 260 * v) % H, 5 + 8 * v, .85) for x, y, v, p in zip(rng.random(60), rng.random(60), rng.random(60) + .4, rng.random(60) * 6)], (255, 252, 250))
        if k == "steam":
            sx, sy = map(float, arg.split(","))
            blobs(fr, [(sx * W + 46 * math.sin(p * 6 + t * 2) * p, sy * H - 330 * p, 26 + 46 * p, .30 * math.sin(math.pi * p)) for p in [((t * .42 + j / 7) % 1) for j in range(7)]], (255, 255, 255))
        if k == "beams":
            m = np.zeros((H // 8, W // 8), "f4")
            for j, x in enumerate((.2, .8)):
                a = .34 * math.sin(t * 1.5 + j * 2.4); e = x * W + a * H * .8
                cv2.fillPoly(m, [np.array([[x * W - 14, -20], [x * W + 14, -20], [e + 200, H * .85], [e - 200, H * .85]]) .astype(int) // 8], .22)
            m = cv2.resize(cv2.GaussianBlur(m, (0, 0), 4), (W, H)); m *= np.linspace(1, .1, H)[:, None]; m = m[..., None]
            fr[:] = np.clip(fr + m * np.array([200, 240, 255]), 0, 255).astype("u1")
        if k == "confetti":
            for x, y, v, p in zip(rng.random(46), rng.random(46), rng.random(46) + .5, rng.random(46) * 6):
                c = [(64, 86, 236), (70, 196, 255), (190, 150, 60), (120, 200, 90)][int(p * 10) % 4]
                b = cv2.boxPoints((((x * W + 50 * math.sin(t * 2 + p)) % W, (y * H + t * 300 * v) % H), (22, 5 + 13 * abs(math.sin(t * 6 + p))), math.degrees(t * 2 + p)))
                cv2.fillConvexPoly(fr, b.astype(int), c, cv2.LINE_AA)
        if k in ("hearts", "hearts2"):
            n = 11 if k == "hearts" else 7
            for j in range(n):
                u = t * .62 - j * .11
                if u <= 0: continue
                u %= 1.0; h = ICON.setdefault("h", heart(150)); x = (.5 + (rng.random(n)[j] - .5) * (.8 if k == "hearts" else .95)) * W
                put(fr, h, x + 34 * math.sin(u * 7 + j), H * (.70 - .62 * u), (.35 + .5 * ((j * 37) % 10) / 10) * back(u * 6), cl((1 - u) * 4), 14 * math.sin(u * 6 + j))
        if k == "title":
            sz = 124 if len(arg) > 7 else 170; im = ICON.setdefault(arg, text_pop(arg, sz))
            u = cl((t - .05) / .34); put(fr, im, W / 2, 285 - 260 * (1 - back(u)) + 5 * math.sin(t * 3), 1, cl(u * 3), 2.2 * math.sin(t * 2.2))
        if k == "bubbles":
            for s, left, x, y, t0 in (("Қазақша?", True, .25, .125, .12), ("По-русски?", False, .775, .195, .72)):
                put(fr, ICON.setdefault(s, bubble(s, left)), x * W, y * H + 7 * math.sin(t * 2.6 + t0 * 5), back((t - t0) / .3) if t > t0 else 0)
        if k == "question":
            q = ICON.setdefault("?", text_pop("?", 210, (255, 214, 92)))
            for x, y, t0, z in ((.2, .17, .05, .8), (.5, .11, .22, 1.15), (.8, .18, .4, .9)):
                put(fr, q, x * W, y * H + 14 * math.sin(t * 3 + t0 * 9), z * back((t - t0) / .28) if t > t0 else 0, 1, 11 * math.sin(t * 3 + t0 * 20))

# ------------------------------------------------------------ рендер
def render(part, only=None, still=None):
    cv2.setNumThreads(1)
    M = mouth(); caps = B.captions(); capc = {}
    st = [s[0] for s in SHOTS] + [DUR]; a, b = (NF * part // 4, NF * (part + 1) // 4) if still is None else (0, 0)
    yy, xx = np.mgrid[0:H, 0:W].astype("f4"); cur = -1
    ff = None if still is not None else subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
        "-crf", "17", "-maxrate", "9M", "-bufsize", "18M", "-pix_fmt", "yuv420p", "-threads", "1", "-r", str(FPS), f"{WK}/p{part}.mp4"], stdin=subprocess.PIPE)
    for f in (range(a, b) if still is None else still):
        t = f / FPS; i = max(j for j in range(len(SHOTS)) if t >= st[j] - 1e-6); s0, key, (z0, z1, dx, dy), kind = SHOTS[i]
        if i != cur:
            cur = i; img = cv2.imread(f"{WK}/{key}_u.png"); dep = cv2.imread(f"{WK}/{key}_d.png", 0).astype("f4") / 255
            V = {0: img}
            if kind == "talk":
                for n, suf in ((1, "h"), (2, "o"), (3, "b")):
                    p = f"{WK}/{key}{suf}_u.png"
                    if os.path.exists(p): V[n] = cv2.imread(p)
        lt, d = t - s0, st[i + 1] - s0; src = img
        if kind == "talk":
            src = V.get(M[int(t * 12)], V.get(2 if M[int(t * 12)] else 0, img))
            if 3 in V and .55 < (lt % 2.6) < .68 and M[int(t * 12)] == 0: src = V[3]
        u = SM(cl(lt / d)) * .5 + cl(lt / d) * .5; z = z0 + (z1 - z0) * u; z *= 1 + .05 * (1 - cl(lt / .22)) ** 2      # лёгкий толчок на склейке
        s = z * W / CW * 1.10; cx, cy = CW / 2 + dx * (u - .5), CH / 2 + dy * (u - .5) + 3 * math.sin(t * 1.7)
        mx, my = (xx - W / 2) / s + cx, (yy - H / 2) / s + cy                                              # камера
        q = cv2.resize(dep, None, fx=.5, fy=.5); zz = cv2.remap(q, mx / 2, my / 2, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE) - .5
        ax = 15 * math.sin(lt * 1.25 - .6) + dx * .5 * (u - .5); push = .045 * (u - .5) * (1 if z1 >= z0 else -1)           # параллакс по глубине
        mx -= zz * ax + zz * push * (xx - W / 2); my -= zz * push * (yy - H / 2) + zz * 5 * math.sin(lt * 1.9)
        fr = cv2.remap(src, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        fx(fr, kind, lt, d, i)
        for ws, c0, c1 in caps:
            if c0 <= t < c1 and t < DUR - .25:
                act = max(j for j, w in enumerate(ws) if t >= w[1] - 1e-6); kk = (c0, act)
                if kk not in capc: capc[kk] = B.cap_img(ws, act)
                e = cl((t - c0) / .12); im = capc[kk]; B.paste(fr, im if e >= 1 else im.resize((int(im.width * (.9 + .1 * e)), int(im.height * (.9 + .1 * e)))), W / 2, CAPY.get(key, B.E["cap_y"]) + im.height / 2)
        if t > DUR - .35: fr = (fr * cl((DUR - t) / .35)).astype("u1")
        if still is not None: cv2.imwrite(f"{WK}/st_{f:05d}.jpg", fr)
        else: ff.stdin.write(fr.tobytes())
    if ff: ff.stdin.close(); assert ff.wait() == 0

if __name__ == "__main__":
    a = sys.argv
    if "--prep" in a: prep()
    elif "--part" in a: render(int(a[a.index("--part") + 1]))
    elif "--still" in a: render(0, still=[int(float(x) * FPS) for x in a[a.index("--still") + 1].split(",")])
    else:
        prep(); ps = [subprocess.Popen([sys.executable] + a + ["--part", str(i)]) for i in range(4)]; assert not any([p.wait() for p in ps])
        open(f"{WK}/l.txt", "w").write("".join(f"file 'p{i}.mp4'\n" for i in range(4)))
        # голос без обработки, только тишина в конце
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{WK}/l.txt", "-i", VOICE, "-map", "0:v", "-map", "1:a", "-af", f"apad=whole_dur={DUR}", "-ar", "48000", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "256k", "-t", str(NF / FPS), "-movflags", "+faststart", OUT], check=True)
