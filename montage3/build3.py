#!/usr/bin/env python3
"""Монтаж 3 (Stories): python3 build3.py A.mov WORKDIR OUT.mp4
WORKDIR: a1080.mkv (прокси 1080x1920@30) и faces0..3.json (faces.py)."""
import json, math, os, re, subprocess, sys, wave
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "montage2"))
W, H, FPS, SR, NP = 1080, 1920, 30, 48000, 4
# EDL=edl_vo.json — версия с озвучкой (align_vo.py), по умолчанию — с живым голосом
E = json.load(open(os.path.join(HERE, os.environ.get("EDL", "edl.json")), encoding="utf-8"))
VO = "words" in E
WORDS = os.path.join(HERE, os.path.dirname(os.environ.get("EDL", "")), "words.txt")
KID = any(k[4] for k in E["keep"])          # есть ли ребёнок в кадре
K, SPD = [k[:5] for k in E["keep"]], E.get("speed", 1.0)
SP = [k[6] if VO else SPD for k in E["keep"]]
OUT0, _t = [], 0.0
for k in K:
    OUT0.append(_t); _t += (k[1] - k[0]) / SPD
VOICE = _t
if VO: OUT0, VOICE = [k[5] for k in E["keep"]], E["voice"]
DUR = VOICE + E["hold"]
NF = int(DUR * FPS)

# ------------------------------------------------------------ субтитры
FONT = ImageFont.truetype(os.path.join(HERE, "..", "montage", "fonts", "Montserrat-Bold.ttf"), 72)
def captions():
    raw = [] if VO else [(m[0], float(m[1]), float(m[2])) for m in
           re.findall(r"(\S+)<([\d.]+)-([\d.]+)>", open(WORDS, encoding="utf-8").read())]
    words = []
    for (a, b, txt, *_), o in zip([] if VO else K, OUT0):
        toks = txt.split()
        src = []
        for w in sorted(raw, key=lambda w: w[1]):
            if a - .12 <= w[1] and w[2] <= b + .12 and not (src and w[1] < src[-1][2] + .02):
                src.append(w)
        if len(src) == len(toks):
            st = [max(a, w[1] - .06) for w in src]
        else:
            print("  пропорционально:", txt, "|", " ".join(w[0] for w in src)) if __name__ == "__main__" and "--part" not in sys.argv else None
            L = sum(len(t) + 2 for t in toks); st, x = [], a
            for t in toks:
                st.append(x); x += (b - a) * (len(t) + 2) / L
        st[0] = a
        words += [[t, o + (s - a) / SPD] for t, s in zip(toks, st)]
    if VO: words = [list(w) for w in E["words"]]
    phr, cur, caps = [], [], []
    for w in words:
        cur.append(w)
        if w[0][-1] in ".,?!:—": phr.append(cur); cur = []
    if cur: phr.append(cur)
    # каждая фраза делится на ровные части <= 26 знаков, предлог не остаётся в конце
    for p in phr:
        ln = lambda i, j: len(" ".join(x[0] for x in p[i:j]))
        k = math.ceil(ln(0, len(p)) / 26); ideal = ln(0, len(p)) / k
        best = {0: (0, [])}
        for j in range(1, len(p) + 1):
            c = []
            for i in best:
                l = ln(i, j)
                pen = (l - ideal) ** 2 + (400 if l > 28 else 0) + (150 if j < len(p) and len(p[j - 1][0]) <= 2 else 0) + 30
                c.append((best[i][0] + pen, best[i][1] + [(i, j)]))
            best[j] = min(c)
        caps += [p[i:j] for i, j in best[len(p)][1]]
    out = []
    for i, c in enumerate(caps):
        end = caps[i + 1][0][1] if i + 1 < len(caps) else DUR
        out.append((c, c[0][1], end))
    return out

SHADOW = [(5, 11, .85), (3, 3, .6)]        # (сдвиг, размытие, сила)
def cap_img(ws, active):
    sp, maxw = FONT.getlength(" "), 860
    lines, cur, cw = [], [], 0
    for i, (t, _) in enumerate(ws):
        l = FONT.getlength(t)
        if cur and cw + sp + l > maxw:
            lines.append((cur, cw)); cur, cw = [], 0
        cw += l + (sp if cur else 0); cur.append((i, t, l))
    lines.append((cur, cw))
    lh, px, py = 90, 34, 20
    bw = int(max(w for _, w in lines)) + 2 * px; bh = lh * len(lines) + 2 * py
    # без подложки: только мягкая тень под буквами
    size = (bw + 40, bh + 40); txt = Image.new("RGBA", size, (255, 255, 255, 0)); d = ImageDraw.Draw(txt)
    for li, (ln, lw) in enumerate(lines):
        x = 20 + (bw - lw) / 2
        for i, t, l in ln:
            d.text((x, 20 + py + li * lh + lh / 2), t, font=FONT, anchor="lm",
                   fill=(255, 190, 50) if i == active else (255, 255, 255))
            x += l + sp
    A = txt.getchannel("A"); im = Image.new("RGBA", size, (0, 0, 0, 0))
    for dy, r, k in SHADOW:
        m = Image.new("L", size, 0); m.paste(A, (0, dy))
        l = Image.new("RGBA", size, (30, 18, 12, 0)); l.putalpha(m.filter(ImageFilter.GaussianBlur(r)).point(lambda v, k=k: min(255, int(v * k))))
        im.alpha_composite(l)
    im.alpha_composite(txt)
    return im

def paste(fr, im, cx, cy):
    """RGBA PIL (RGB) на кадр BGR с обрезкой по краям"""
    a = np.asarray(im); h, w = a.shape[:2]; x, y = int(cx - w / 2), int(cy - h / 2)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    s = a[y0 - y:y1 - y, x0 - x:x1 - x].astype(np.float32); al = s[..., 3:] / 255
    fr[y0:y1, x0:x1] = (fr[y0:y1, x0:x1] * (1 - al) + s[..., 2::-1] * al).astype(np.uint8)

# ------------------------------------------------------------ мишка
def bear(mood, blink, S=900):
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); u = S / 100
    B, D, M, N = (196, 138, 88), (124, 78, 45), (243, 220, 188), (56, 34, 24)
    e = lambda cx, cy, rx, ry, **k: d.ellipse(((cx - rx) * u, (cy - ry) * u, (cx + rx) * u, (cy + ry) * u), **k)
    for x in (17, 83):
        e(x, 19, 15, 15, fill=B, outline=D, width=int(1.4 * u)); e(x, 20, 8, 8, fill=(236, 170, 150))
    e(50, 54, 45, 44, fill=B, outline=D, width=int(1.4 * u))
    e(50, 71, 21, 16, fill=M); e(50, 62.5, 6.5, 4.6, fill=N); e(48, 61, 2, 1.2, fill=(150, 120, 105))
    for x in (19, 81): e(x, 68, 7, 4.5, fill=(238, 150, 130))
    for x in (30, 70):
        if blink: d.arc(((x - 6) * u, 45 * u, (x + 6) * u, 53 * u), 0, 180, fill=N, width=int(1.8 * u))
        else:
            e(x, 49, 6.2, 7, fill=N); e(x + 2, 46.5, 2.1, 2.3, fill=(255, 255, 255)); e(x - 2, 52, 1, 1, fill=(255, 255, 255))
    d.line((50 * u, 66 * u, 50 * u, 71 * u), fill=N, width=int(1.6 * u))
    if mood == "grumpy":
        d.arc((41 * u, 73 * u, 59 * u, 87 * u), 205, 335, fill=N, width=int(2 * u))
        for s in (-1, 1): d.line(((50 + s * 29) * u, 33 * u, (50 + s * 13) * u, 40 * u), fill=N, width=int(2.8 * u))
    else:
        for s in (-1, 1): d.arc(((50 + s * 5.2 - 5.2) * u, 65 * u, (50 + s * 5.2 + 5.2) * u, 77 * u), 5, 175, fill=N, width=int(2 * u))
        for s in (-1, 1): d.arc(((50 + s * 20 - 6) * u, 33 * u, (50 + s * 20 + 6) * u, 43 * u), 205, 335, fill=N, width=int(2 * u))
    return im

# ------------------------------------------------------------ лица
def load_faces(work):
    F = {}
    for i in range(4): F.update(json.load(open(os.path.join(work, f"faces{i}.json"))))
    return {int(k): v for k, v in F.items()}

def child_mask(f, dad):
    """маска кожи/волос, входящих в кадр слева или снизу (не папа)"""
    s = cv2.resize(f, (540, 960), interpolation=cv2.INTER_AREA)
    L = cv2.cvtColor(cv2.GaussianBlur(s, (9, 9), 0), cv2.COLOR_BGR2LAB)
    m = ((L[..., 1] > 135) | (L[..., 0] < 95)).astype(np.uint8); m[:500] = 0
    if dad is not None:
        yb = int((dad[1] + dad[3]) / 2)
        m[:yb, max(0, int(dad[0] / 2) - 4):] = 0; m[yb:, max(0, int((dad[0] + dad[2] * .08) / 2)):] = 0
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    o = np.zeros_like(m); box = None
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a > 40 and (x < 4 or (y + h >= 957 and y > 760)):
            o[lab == i] = 1
            if x < 4 and a > 400 and (box is None or a > box[3]): box = (int(x + w) * 2, int(y) * 2, h, a)
    return o, box

def track(work, si):
    """центр/ширина лица ребёнка по кадрам сцен с мишкой (кадр исходника -> cx, cy, w)"""
    F, res = load_faces(work), {}
    scenes = [(46.0, 51.2), (117.98, 121.6)]
    for a, b in [scenes[si]]:
        f0, f1 = int(a * 30), int(b * 30) + 2
        rd = Reader(os.path.join(work, "a1080.mkv"), f0)
        P = []
        for f in range(f0, f1):
            fr = rd.get(f); fs = F.get(f, [])
            if si == 0:
                kids = [x for x in fs if x[1] + x[3] / 2 > 1200 and x[0] + x[2] / 2 < 480]
                dads = [x for x in fs if x not in kids]
                k = max(kids, key=lambda x: x[4]) if kids else None
                if k and k[0] > 45: P.append((k[0] + k[2] / 2, k[1] + k[3] / 2, max(k[2], 365))); continue
                _, bx = child_mask(fr, max(dads, key=lambda x: x[2]) if dads else None)
                P.append((bx[0] - 190, bx[1] + 415, 365.) if bx else None)
            else:
                k = max(fs, key=lambda x: x[2]) if fs else None
                P.append((k[0] + k[2] / 2, k[1] + k[3] / 2, k[2]) if k else None)
        rd.close()
        ok = [i for i, p in enumerate(P) if p]
        A = np.array([[np.interp(i, ok, [P[j][c] for j in ok]) for c in range(3)] for i in range(len(P))])
        if si == 0:                                     # до появления — за краем кадра
            A[:ok[0], 0] = -260
        G = lambda v, s: np.convolve(np.pad(v, 9, mode="edge"), (lambda g: g / g.sum())(np.exp(-np.arange(-9, 10) ** 2 / (2 * s * s))), "valid")
        A = np.stack([G(A[:, 0], 1.0), G(A[:, 1], 1.0), G(A[:, 2], 5)], 1)
        for i, p in enumerate(A): res[f0 + i] = [float(v) for v in p]
    json.dump(res, open(os.path.join(work, f"track{si}.json"), "w"))

class Reader:
    def __init__(s, path, f0):
        s.n = f0 - 1; s.last = None
        s.p = subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "1", "-ss", f"{max(0, f0 / 30 - .005):.4f}", "-i", path,
                                "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    def get(s, f):
        while s.n < f:
            b = s.p.stdout.read(W * H * 3)
            if len(b) < W * H * 3: break
            s.last = np.frombuffer(b, np.uint8).reshape(H, W, 3); s.n += 1
        return s.last
    def close(s): s.p.stdout.close(); s.p.kill(); s.p.wait()

def grade_lut():
    x = np.arange(256) / 255.
    c = lambda g, gain: np.clip((np.clip(x * gain, 0, 1) ** g - .5) * 1.07 + .5, 0, 1)
    return (np.stack([c(.93, 1.05), c(.96, 1.0), c(.97, .98)], 1) * 255).astype(np.uint8)[None]   # BGR: меньше желтизны

def render(work, part):
    cv2.setNumThreads(1)
    F = load_faces(work)
    T = {int(k): v for i in ((0, 1) if KID else ()) for k, v in json.load(open(os.path.join(work, f"track{i}.json"))).items()}
    caps = captions(); lut = grade_lut(); prox = os.path.join(work, "a1080.mkv")
    bears = {(m, b): bear(m, b) for m in ("grumpy", "happy") for b in (0, 1)}
    a, b = NF * part // NP, NF * (part + 1) // NP
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", "30", "-i", "-",
                            "-threads", "2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-maxrate", "9M", "-bufsize", "18M", "-pix_fmt", "yuv420p",
                            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                            os.path.join(work, f"part{part}.mp4")], stdin=subprocess.PIPE)
    seg, rd, hist, cache = -1, None, [], {}
    for n in range(a, b):
        t = n / FPS
        i = max(j for j, o in enumerate(OUT0) if o <= t + 1e-6)
        s0, s1, _, z, mood = K[i]
        sf = int(round((s0 + (t - OUT0[i]) * SP[i]) * 30))
        if i != seg:
            if rd: rd.close()
            rd = Reader(prox, sf); seg, hist = i, []
            med = [max(F[f], key=lambda x: x[2]) for f in range(int(s0 * 30), int(s1 * 30)) if F.get(f)]
            fx = np.median([m[0] + m[2] / 2 for m in med]); fy = np.median([m[1] + m[3] / 2 for m in med])
        fr = rd.get(sf).copy()
        if KID and sf > 44 * 30:
            if mood != "happy":
                dads = [x for x in F.get(sf, []) if not (x[1] + x[3] / 2 > 1200 and x[0] + x[2] / 2 < 480 and x[2] < 440)]
                m, _ = child_mask(fr, max(dads, key=lambda x: x[2]) if dads else None)
            else: m = np.zeros((960, 540), np.uint8)
            if mood:
                cx, cy, w = T[min(sf, max(q for q in T if (q < 3000) == (sf < 3000)))]; m[max(0, int((cy + .5 * w) / 2)):] = 0
                cv2.ellipse(m, (int(cx / 2), int((cy - .14 * w) / 2)), (int(w * .33), int(w * .4)), 0, 0, 360, 1, -1)
            hist = (hist + [m])[-3:]
            m = np.maximum.reduce(hist)
            if m.any():
                m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (33, 33)))
                al = cv2.resize(cv2.GaussianBlur(m.astype(np.float32), (17, 17), 0), (W, H))[..., None]
                bl = cv2.resize(cv2.GaussianBlur(cv2.resize(fr, (27, 48), interpolation=cv2.INTER_AREA), (3, 3), 0), (W, H), interpolation=cv2.INTER_CUBIC)
                fr = (fr * (1 - al) + bl * al).astype(np.uint8)
        fr = cv2.LUT(fr, lut)
        if mood:
            cx, cy, w = T[min(sf, max(q for q in T if (q < 3000) == (sf < 3000)))]
            sz = w * (1.92 if mood == 'grumpy' else 1.72); bob = math.sin(t * 5.2)
            im = bears[(mood, int((t % 1.9) < .13))].resize((int(sz * (1 + .012 * bob)), int(sz * (1.06 - .012 * bob))), Image.LANCZOS)
            paste(fr, im.rotate(2.5 * math.sin(t * 2.6), Image.BICUBIC), cx, cy - (.25 if mood == 'grumpy' else .18) * w)
        u = (t - OUT0[i]) / max(.1, (s1 - s0) / SP[i])
        zz = z if mood else z + .018 * min(u, 1)
        if zz > 1.001:
            cw, ch = W / zz, H / zz
            x0 = min(max(fx - cw / 2, 0), W - cw); y0 = min(max(fy - ch * E.get("face_y", .62), 0), H - ch)
            fr = cv2.warpAffine(fr, np.float32([[zz, 0, -x0 * zz], [0, zz, -y0 * zz]]), (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        for ci, (ws, cs, ce) in enumerate(caps):
            if cs <= t < ce:
                act = max(j for j, w in enumerate(ws) if w[1] <= t + 1e-3)
                if t > VOICE + .1: act = -1
                if (ci, act) not in cache: cache[(ci, act)] = cap_img(ws, act)
                im = cache[(ci, act)]; q = min(1, (t - cs) / .13)
                if q < 1:
                    k = .86 + .14 * (1 - (1 - q) ** 3)
                    im = im.resize((int(im.width * k), int(im.height * k)), Image.BILINEAR)
                paste(fr, im, W / 2, E.get("cap_y", 262) + cache[(ci, act)].height / 2 - 20)
        if t > DUR - .35: fr = (fr * max(0, (DUR - t) / .35)).astype(np.uint8)
        enc.stdin.write(fr.tobytes())
    enc.stdin.close(); sys.exit(enc.wait())

# ------------------------------------------------------------ звук
def audio(src, work):
    import build2 as B2
    if not VO:
        raw = os.path.join(work, "a48.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:a:0", "-ac", "1", "-ar", str(SR), raw], check=True)
        w = wave.open(raw); x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float64) / 32768
        ps = []
        for a, b, *_ in K:
            s = x[int(a * SR):int(b * SR)].copy(); n = int(.014 * SR)
            s[:n] *= np.linspace(0, 1, n); s[-n:] *= np.linspace(1, 0, n); ps.append(s)
        def wr(p, v):
            with wave.open(p, "wb") as f:
                f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes((np.clip(v, -1, 1) * 32767).astype("<i2").tobytes())
        wr(os.path.join(work, "v.wav"), np.concatenate(ps))
    n = int(DUR * SR); bed = B2.music(DUR)[:n] * 10 ** (-25 / 20)
    wh = B2.whoosh()
    for i, k in enumerate(K):                          # мягкий «вжух» только на появлении мишки
        if k[4] and not K[i - 1][4]:
            j = int((OUT0[i] - .3) * SR); m = min(len(wh), n - j); bed[j:j + m] += .16 * wh[:m]
    wr(os.path.join(work, "bed.wav"), bed)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(work, "v.wav"), "-i", os.path.join(work, "bed.wav"), "-filter_complex",
        ("[0]highpass=f=70,acompressor=threshold=-20dB:ratio=2:attack=8:release=160," if VO else
         f"[0]atempo={SPD},highpass=f=80,afftdn=nr=10:nf=-42,equalizer=f=3200:t=q:w=1.2:g=2,acompressor=threshold=-22dB:ratio=3:attack=6:release=140,") +
        ""
        f"loudnorm=I=-15:TP=-1.5:LRA=7,aresample={SR},apad[v];[v][1]amix=2:duration=shortest:normalize=0,alimiter=limit=0.94,aformat=channel_layouts=stereo[o]",
        "-map", "[o]", "-ar", str(SR), os.path.join(work, "mix.wav")], check=True)

if __name__ == "__main__":
    src, work, out = sys.argv[1:4]
    if "--track" in sys.argv: track(work, int(sys.argv[-1])); sys.exit()
    if "--part" in sys.argv: render(work, int(sys.argv[-1]))
    print(f"длительность {DUR:.1f} c"); captions()
    if "--info" in sys.argv: print(" / ".join(" ".join(w[0] for w in c[0]) for c in captions()))
    if "--info" in sys.argv: sys.exit()
    ps = [subprocess.Popen([sys.executable, __file__, src, work, out, "--audio"])] if "--audio" not in sys.argv else None
    if ps is None: audio(src, work); sys.exit()
    tr = [subprocess.Popen([sys.executable, __file__, src, work, out, '--track', str(i)]) for i in ((0, 1) if KID else ())]
    assert not any([p.wait() for p in tr])
    ps += [subprocess.Popen([sys.executable, __file__, src, work, out, "--part", str(i)]) for i in range(NP)]
    assert not any([p.wait() for p in ps])
    lst = os.path.join(work, "parts.txt"); open(lst, "w").write("".join(f"file 'part{i}.mp4'\n" for i in range(NP)))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", os.path.join(work, "mix.wav"), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", out], check=True)
