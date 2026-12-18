#!/usr/bin/env python3
"""Montage 2: talking head (A) + championship B-roll (B), reference-inspired graphics.

usage: python3 build2.py A.mov B.mp4 WORKDIR OUT.mp4 [--fast]
WORKDIR must hold A_chunks.json (whisper words per VAD chunk of A, source seconds).
All music / SFX are synthesized here.
"""
import json, math, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "montage", "fonts")
W, H, FPS, SR = 1080, 1920, 30, 48000
CREAM = (246, 238, 222)
APW, APH = 1350, 2400            # A proxy size (headroom for punch-ins)

EDL = json.load(open(os.path.join(HERE, "edl.json"), encoding="utf-8"))["keep"]
OUT0 = []
_t = 0.0
for a, b, _ in EDL:
    OUT0.append(_t)
    _t += b - a
VOICE_DUR = _t
END_CARD = 2.6
DUR = VOICE_DUR + END_CARD


def s2o(src):
    """source time of A -> output time (clamped into the kept range that holds it)"""
    for (a, b, _), o in zip(EDL, OUT0):
        if a - 0.05 <= src <= b + 0.05:
            return o + min(max(src, a), b) - a
    raise ValueError(src)


# ---------------------------------------------------------------- picture plan (output seconds)
# B-roll cutaways: (out_start, out_end, B_src_start, push-in)
BROLL = [
    (1.08, 2.37, 54.10, 1.06),   # "я занял второе место" -> plaque
    (3.20, 4.60, 1.00, 1.05),    # Moscow City
    (4.60, 6.20, 5.45, 1.05),    # Red Square
    (6.20, 7.40, 13.80, 1.04),   # expo hall
    (9.80, 11.72, 41.90, 1.05),  # Vega Natura milk + cup
    (15.30, 18.11, 17.00, 1.05), # steaming milk
    (29.60, 31.40, 29.10, 1.05), # pink cup pour
    (31.40, 33.00, 31.50, 1.04), # top shot, two cups
    (33.00, 34.58, 37.30, 1.05), # pour close
    (36.60, 39.00, 21.30, 1.05), # pouring, side
    (39.00, 40.86, 44.80, 1.04), # table full of cups
    (40.86, 43.30, 34.50, 1.05), # him with milk pack
    (43.30, 44.60, 26.60, 1.05), # grinder / pitcher
    (53.66, 55.40, 47.80, 1.04), # arm raised
    (55.40, 56.74, 51.35, 1.05), # smiling with bag
    (56.74, 59.30, 38.00, 1.05), # latte pour into cup
]
WHIPS = [3.20, 18.11, 26.82, 53.66, 59.30]   # zoom-blur transitions (+ muffled whoosh)
FLASH = [1.08]                               # soft white flash on the plaque reveal


def a_shots():
    """talking-head segments between cutaways, each with a framing; alternates wide / close like a 2-camera shoot"""
    cuts = sorted({0.0, VOICE_DUR} | {o for o in OUT0} | {b[0] for b in BROLL} | {b[1] for b in BROLL})
    shots, k = [], 0
    sentence_starts = [o for (a, b, txt), o in zip(EDL, OUT0)]
    for s, e in zip(cuts, cuts[1:]):
        if e - s < 1e-3 or any(b0 <= s + 1e-3 and e <= b1 + 1e-3 for b0, b1, *_ in BROLL):
            continue
        shots.append([s, e])
    # merge consecutive A pieces into "camera" blocks, switch framing every block
    merged = []
    for s, e in shots:
        if merged and abs(merged[-1][1] - s) < 1e-3 and (e - merged[-1][0]) < 4.5:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    out = []
    for i, (s, e) in enumerate(merged):
        style = ["wide", "close", "mid"][i % 3]
        out.append((s, e, style))
    return out


def framing(style, u):
    """zoom for A at progress u (0..1) inside its shot"""
    if style == "wide":
        return 1.0 + 0.05 * u            # slow push-in
    if style == "close":
        return 1.30
    return 1.15 - 0.03 * u               # slow pull-out


# ---------------------------------------------------------------- text
BIG = ImageFont.truetype(os.path.join(FONTS, "Montserrat-Bold.ttf"), 60)
SMALL = ImageFont.truetype(os.path.join(FONTS, "Montserrat-SemiBold.ttf"), 42)
END_F = ImageFont.truetype(os.path.join(FONTS, "Montserrat-Bold.ttf"), 76)


def text_img(txt, font, track, color, shadow_a, blur):
    asc, desc = font.getmetrics()
    widths = [font.getlength(c) + track for c in txt]
    tw = int(sum(widths) - track) + 1
    pad = 28
    im = Image.new("RGBA", (tw + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0))
    fill = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(fill)
    x = pad
    for c, w in zip(txt, widths):
        d.text((x, pad), c, font=font, fill=255)
        x += w
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.putalpha(fill.point(lambda v: v * shadow_a // 255).filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(sh, (0, 4))
    col = Image.new("RGBA", im.size, color + (255,))
    col.putalpha(fill)
    im.alpha_composite(col)
    return im, pad, tw


def word_times(a, b, txt, chunks):
    toks = txt.split()
    src = [w for c in chunks for w in c["words"] if a - 0.02 <= (w["s"] + w["e"]) / 2 <= b + 0.02]
    if len(src) == len(toks):
        return [(t, max(a, w["s"]), min(b, w["e"])) for t, w in zip(toks, src)]
    s0 = max(a, src[0]["s"]) if src else a
    e0 = min(b, src[-1]["e"]) if src else b
    L = sum(len(t) + 2 for t in toks)
    out, acc = [], s0
    for t in toks:
        d = (e0 - s0) * (len(t) + 2) / L
        out.append((t, acc, acc + d))
        acc += d
    return out


def build_text(chunks):
    words = []                                       # (text, out_s, out_e, sentence_end)
    for (a, b, txt), o in zip(EDL, OUT0):
        for t, s, e in word_times(a, b, txt, chunks):
            words.append([t, o + s - a, o + e - a])
    # --- small subtitles: <=4 words / 24 chars, break after punctuation
    subs, cur = [], []
    for w in words:
        cur.append(w)
        txt = " ".join(x[0] for x in cur)
        if w[0][-1] in ".,?!—" or len(cur) >= 4 or len(txt) > 22:
            subs.append([txt, cur[0][1], cur[-1][2]]); cur = []
    if cur:
        subs.append([" ".join(x[0] for x in cur), cur[0][1], cur[-1][2]])
    for i in range(len(subs) - 1):
        if subs[i + 1][1] - subs[i][2] < 0.5:
            subs[i][2] = subs[i + 1][1]
    subs[-1][2] = VOICE_DUR + 0.2
    # --- kinetic blocks: a block ends at sentence end; sides alternate top-left / top-right
    blocks, cur = [], []
    for w in words:
        cur.append(w)
        if w[0][-1] in ".?!" or len(cur) >= 7:
            blocks.append(cur); cur = []
    if cur:
        blocks.append(cur)
    lines_out, block_starts = [], []
    for bi, blk in enumerate(blocks):
        lines, buf = [], []
        for i, (t, s, e) in enumerate(blk):
            clean = t.lower().strip(",.?!—").replace("vega", "vega").strip()
            if not clean:
                continue
            buf.append((clean, s, e))
            if len(clean) > 3 or i == len(blk) - 1 or len(" ".join(x[0] for x in buf)) >= 9:
                lines.append((" ".join(x[0] for x in buf), buf[0][1], buf[-1][2])); buf = []
        if len(lines) > 1 and len(lines[-1][0]) <= 3:
            p, q = lines[-2], lines[-1]
            lines[-2:] = [(p[0] + " " + q[0], p[1], q[2])]
        # join two short neighbours on one line ("рисовать не") to keep stacks compact
        n = len(lines)
        blk_end = blk[-1][2]
        block_starts.append(blk[0][1])
        side = "L" if bi % 2 == 0 else "R"
        for li, (txt, s, e) in enumerate(lines):
            t_out = lines[li + 3][1] if li + 3 < n else blk_end + 0.35 + 0.12 * (li - max(0, n - 3))
            lines_out.append(dict(txt=txt, t_in=s, t_out=min(t_out, VOICE_DUR), slot=li, blk=bi,
                                  push=li + 3 < n, side=side))
    # only one block on screen: a new block sends the previous one away
    for b in lines_out:
        nxt = [s for s in block_starts if s > b["t_in"] + 1e-6]
        if nxt and b["blk"] + 1 < len(block_starts):
            b["t_out"] = min(b["t_out"], block_starts[b["blk"] + 1] - 0.05)
    return lines_out, subs, block_starts


def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3


# ---------------------------------------------------------------- progress frame (rounded rect drawn clockwise from top centre)
FR_L, FR_T, FR_R, FR_B, FR_RAD = 34, 54, W - 34, H - 120, 56


def frame_path():
    pts = []
    def arc(cx, cy, a0, a1):
        for k in range(24):
            a = math.radians(a0 + (a1 - a0) * k / 23)
            pts.append((cx + FR_RAD * math.cos(a), cy + FR_RAD * math.sin(a)))
    pts.append((W / 2, FR_T))
    arc(FR_R - FR_RAD, FR_T + FR_RAD, -90, 0)
    arc(FR_R - FR_RAD, FR_B - FR_RAD, 0, 90)
    arc(FR_L + FR_RAD, FR_B - FR_RAD, 90, 180)
    arc(FR_L + FR_RAD, FR_T + FR_RAD, 180, 270)
    pts.append((W / 2, FR_T))
    seg = [math.dist(p, q) for p, q in zip(pts, pts[1:])]
    return pts, seg, sum(seg)


PATH, SEG, PLEN = frame_path()


def draw_progress(d, frac, alpha):
    L = frac * PLEN
    out = [PATH[0]]
    for (p, q), s in zip(zip(PATH, PATH[1:]), SEG):
        if L <= 0:
            break
        if L >= s:
            out.append(q)
        else:
            out.append((p[0] + (q[0] - p[0]) * L / s, p[1] + (q[1] - p[1]) * L / s))
        L -= s
    col = CREAM + (int(255 * alpha),)
    if len(out) > 1:
        d.line(out, fill=col, width=7, joint="curve")
    for x, y in (out[0], out[-1]):
        d.ellipse((x - 3.5, y - 3.5, x + 3.5, y + 3.5), fill=col)


# ---------------------------------------------------------------- overlay renderer
def overlay_frame(t, lines, subs, cache):
    fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(fr)
    # progress frame: dot appears at 0.3 s, completes right as the voice ends, fades on the end card
    if t > 0.3:
        frac = min(1.0, (t - 0.3) / (VOICE_DUR - 0.3))
        alpha = 1.0 if t < VOICE_DUR + 1.2 else max(0.0, 1 - (t - VOICE_DUR - 1.2) / 0.5)
        draw_progress(d, frac, alpha)
    for b in lines:
        if t < b["t_in"] or t > b["t_out"] + 0.22:
            continue
        k = ease((t - b["t_in"]) / 0.22) if t < b["t_in"] + 0.22 else (
            1 - ease((t - b["t_out"]) / 0.22) if t > b["t_out"] else 1.0)
        if k <= 0:
            continue
        imgs, pad, tw = cache[b["txt"]]
        img = imgs[min(3, int((1 - k) * 4))]
        if k < 1:
            img = img.copy()
            img.putalpha(img.getchannel("A").point(lambda v, k=k: int(v * k)))
        shift = sum(ease((t - o["t_out"]) / 0.25) for o in lines
                    if o["blk"] == b["blk"] and o["push"] and o["slot"] < b["slot"] and t > o["t_out"])
        y = 150 + (b["slot"] - shift) * 54 - pad
        stair = 0 if b["slot"] == 0 else 40
        x = (90 + stair - pad) if b["side"] == "L" else (W - 90 - stair - tw - pad)
        fr.alpha_composite(img, (int(x), int(y)))
    for txt, s, e, img, pad in subs:
        if s <= t < e:
            fr.alpha_composite(img, ((W - img.width) // 2, 1585 - pad))
    # end card text
    if t > VOICE_DUR + 0.25:
        k = ease((t - VOICE_DUR - 0.25) / 0.5) * (1 - ease((t - DUR + 0.45) / 0.45))
        for i, (img, pad, tw) in enumerate(cache["__end"]):
            kk = ease((t - VOICE_DUR - 0.25 - 0.18 * i) / 0.5) * (1 - ease((t - DUR + 0.45) / 0.45))
            if kk <= 0:
                continue
            im = img.copy()
            im.putalpha(im.getchannel("A").point(lambda v, kk=kk: int(v * kk)))
            fr.alpha_composite(im, ((W - img.width) // 2, int(840 + i * 84 - pad + (1 - kk) * 18)))
    return fr


# ---------------------------------------------------------------- audio synthesis
rng = np.random.default_rng(11)


def lp(x, fc):
    fc = np.broadcast_to(np.asarray(fc, float), x.shape)
    a = np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y


def whoosh(d=0.7):
    n = int(d * SR)
    t = np.arange(n) / SR
    pk = 0.40
    env = np.where(t < pk, (t / pk) ** 2.2, np.exp(-(t - pk) / 0.11))
    fc = 220 + 800 * np.where(t < pk, t / pk, np.exp(-(t - pk) / 0.14))
    x = lp(lp(rng.standard_normal(n), fc), fc) + 0.35 * np.sin(2 * np.pi * (55 + 40 * t) * t)
    x *= env
    return x / np.abs(x).max()


def click():
    n = int(0.12 * SR)
    x = np.zeros(n)
    for off, amp in ((0, 1.0), (int(0.05 * SR), 0.5)):
        m = int(0.012 * SR)
        t = np.arange(m) / SR
        b = (rng.standard_normal(m) * 0.6 + np.sin(2 * np.pi * 1800 * t)) * np.exp(-t / 0.0018)
        b += 0.5 * np.sin(2 * np.pi * 400 * t) * np.exp(-t / 0.004)
        x[off:off + m] += amp * b
    x = lp(x, 3200)
    return x / np.abs(x).max()


def boom():
    n = int(1.2 * SR)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * (38 + 50 * np.exp(-t * 6)) * t) * np.exp(-t * 3.2)
    x += 0.25 * lp(rng.standard_normal(n), 300) * np.exp(-t * 8)
    return x / np.abs(x).max()


def keys(freq, d, vel):
    n = int(d * SR)
    t = np.arange(n) / SR
    x = (np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t * 3)
         + 0.1 * np.sin(2 * np.pi * 3 * freq * t) * np.exp(-t * 7))
    env = np.exp(-t * 1.1) * np.minimum(1, t / 0.012) * np.minimum(1, (d - t) / 0.1)
    return vel * x * env * (1 + 0.12 * np.sin(2 * np.pi * 4 * t))


def music(total):
    bpm, n = 86, int(total * SR)
    beat = 60 / bpm
    bar = 4 * beat
    out = np.zeros(n + SR * 4)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    prog = [[57, 60, 64, 67, 71], [53, 57, 60, 64], [48, 52, 55, 59, 62], [55, 59, 62, 65]]  # Am9 Fmaj7 Cmaj9 G7
    t0, ci = 0.0, 0
    while t0 < total + bar:
        ch = prog[ci % 4]
        for j, m in enumerate(ch):
            for rep in (0, 2):                              # two soft hits per bar
                s = keys(hz(m), bar * 0.49, 0.18 if rep == 0 else 0.11)
                i = int((t0 + rep * beat + j * 0.014) * SR)
                out[i:i + len(s)] += s[: len(out) - i]
        bs = keys(hz(ch[0] - 24), bar * 0.95, 0.55)
        i = int(t0 * SR)
        out[i:i + len(bs)] += bs[: len(out) - i]
        if t0 > 1.5:                                        # drums enter after the hook
            for k in range(4):
                i = int((t0 + k * beat) * SR)
                if k in (0, 2):
                    m = int(0.35 * SR); tt = np.arange(m) / SR
                    kick = np.sin(2 * np.pi * (44 + 75 * np.exp(-tt * 26)) * tt) * np.exp(-tt * 9)
                    out[i:i + m] += 0.85 * kick[: len(out) - i]
                if k in (1, 3):
                    m = int(0.22 * SR)
                    sn = lp(rng.standard_normal(m), 2000) * np.exp(-np.arange(m) / SR * 20)
                    out[i:i + m] += 0.35 * sn[: len(out) - i]
                for h in (0, 0.5):
                    hi = int((t0 + (k + h) * beat + (0.025 if h else 0)) * SR)
                    m = int(0.04 * SR)
                    hh = rng.standard_normal(m)
                    hh = (hh - lp(hh, 6500)) * np.exp(-np.arange(m) / SR * 80)
                    out[hi:hi + m] += 0.10 * hh[: len(out) - hi]
        t0 += bar
        ci += 1
    out = lp(out[:n], 2800)
    out += 0.0025 * lp(rng.standard_normal(n), 1400)
    out /= np.abs(out).max()
    f = np.ones(n)
    fi, fo = int(0.3 * SR), int(1.6 * SR)
    f[:fi] = np.linspace(0, 1, fi)
    f[-fo:] = np.linspace(1, 0, fo) ** 1.5
    return out * f


def build_fx_bed(block_starts, path):
    n = int(DUR * SR)
    bed = music(DUR) * 10 ** (-23 / 20)
    fx = np.zeros(n + 2 * SR)
    def put(sig, t, g):
        i = int(t * SR)
        j = max(0, i)
        fx[j:i + len(sig)] += g * sig[j - i:][: len(fx) - j]
    w = whoosh()
    for t in WHIPS:
        put(w, t - 0.40, 0.30)
    c = click()
    for t in block_starts[1::2]:                       # click on every second text block, not every one
        put(c, t, 0.16)
    put(boom(), FLASH[0] - 0.02, 0.30)
    put(w, VOICE_DUR - 0.25, 0.22)                     # into the end card
    mix = bed + fx[:n]
    st = (np.clip(np.stack([mix, mix], 1), -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(st.tobytes())


# ---------------------------------------------------------------- video sources
class Reader:
    """sequential raw-frame reader of a proxy from a given time"""
    def __init__(self, path, start, w, h):
        self.w, self.h = w, h
        self.p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{start:.3f}", "-i", path,
                                   "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
        self.last = None

    def next(self):
        buf = self.p.stdout.read(self.w * self.h * 3)
        if len(buf) == self.w * self.h * 3:
            self.last = Image.frombuffer("RGB", (self.w, self.h), buf)
        return self.last

    def close(self):
        self.p.stdout.close(); self.p.kill(); self.p.wait()


def zoom_crop(img, z, ax=0.5, ay=0.5, base_cover=True):
    """crop a W:H window of 1/z of the cover size around anchor, resize to W x H"""
    iw, ih = img.size
    cw, ch = iw / z, ih / z
    x0 = min(max(ax * iw - cw / 2, 0), iw - cw)
    y0 = min(max(ay * ih - ch / 2, 0), ih - ch)
    return img.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + cw, y0 + ch))


def zoom_blur(img, k):
    acc = np.asarray(img, np.float32)
    n = 5
    for i in range(1, n):
        acc += np.asarray(zoom_crop(img, 1 + 0.035 * i * k), np.float32)
    return Image.fromarray((acc / n).astype(np.uint8))


def main():
    a_src, b_src, work, out = sys.argv[1:5]
    fast = "--fast" in sys.argv
    chunks = json.load(open(os.path.join(work, "A_chunks.json"), encoding="utf-8"))
    pa, pb = os.path.join(work, "A_proxy.mkv"), os.path.join(work, "B_proxy.mkv")
    if not os.path.exists(pa):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a_src, "-map", "0:v:0", "-map", "0:a:0",
                        "-vf", f"scale={APW}:{APH}:flags=lanczos,fps={FPS},"
                        "eq=contrast=1.10:saturation=0.92:gamma=0.94,"
                        "colorbalance=rs=0.03:gs=0.0:bs=-0.04:rm=0.02:bm=-0.03:rh=-0.02:bh=0.02,"
                        "vignette=PI/4.5",
                        "-c:v", "libx264", "-crf", "13", "-preset", "fast", "-c:a", "pcm_s16le",
                        "-ar", str(SR), "-ac", "1", pa], check=True)
    if not os.path.exists(pb):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", b_src,
                        "-vf", f"fps={FPS},scale={W}:{H}:flags=lanczos,"
                        "eq=contrast=1.06:saturation=0.95:gamma=0.97,colorbalance=rs=0.02:bs=-0.02,vignette=PI/5",
                        "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-c:a", "pcm_s16le",
                        "-ar", str(SR), "-ac", "1", pb], check=True)

    lines, subs, block_starts = build_text(chunks)
    cache = {}
    for b in lines:
        if b["txt"] not in cache:
            im, pad, tw = text_img(b["txt"], BIG, -2, CREAM, 170, 9)
            cache[b["txt"]] = ([im] + [im.filter(ImageFilter.GaussianBlur(r)) for r in (2, 4, 7)], pad, tw)
    subs = [[t, s, e, *text_img(t, SMALL, 0, (255, 255, 255), 220, 6)[:2]] for t, s, e in subs]
    cache["__end"] = [text_img(t, END_F, -2, CREAM, 0, 1) for t in ("латте-арт —", "это то,", "что я люблю")]

    # audio: voice from A ranges + B ambience under cutaways + synthesized bed
    bed = os.path.join(work, "bed2.wav")
    build_fx_bed(block_starts, bed)
    ins, fa = [], []
    for i, (a, b, _) in enumerate(EDL):
        ins += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", pa]
        fa.append(f"[{i}:a]asetpts=PTS-STARTPTS,afade=t=in:d=0.012,afade=t=out:st={b - a - 0.015:.3f}:d=0.015[a{i}]")
    nb = len(EDL)
    for j, (s, e, bs, _) in enumerate(BROLL):
        ins += ["-ss", f"{bs:.3f}", "-t", f"{e - s:.3f}", "-i", pb]
        fa.append(f"[{nb + j}:a]asetpts=PTS-STARTPTS,highpass=f=120,lowpass=f=7000,"
                  f"afade=t=in:d=0.15,afade=t=out:st={max(0, e - s - 0.2):.3f}:d=0.2,"
                  f"volume=0.16,adelay={int(s * 1000)}|{int(s * 1000)}[b{j}]")
    graph = ";".join(fa) + ";" + "".join(f"[a{i}]" for i in range(nb)) + f"concat=n={nb}:v=0:a=1,"
    graph += ("highpass=f=75,afftdn=nf=-30,equalizer=f=3500:t=q:w=1.2:g=2,"
              "acompressor=threshold=-20dB:ratio=3:attack=6:release=120,"
              f"loudnorm=I=-15:TP=-1.5:LRA=7,aresample={SR},apad[voice];")
    graph += "".join(f"[b{j}]" for j in range(len(BROLL))) + f"amix=inputs={len(BROLL)}:normalize=0[amb];"
    ib = nb + len(BROLL)
    graph += f"[voice][amb][{ib}:a]amix=inputs=3:duration=longest:normalize=0,atrim=0:{DUR:.3f},alimiter=limit=0.95[aout]"
    ins += ["-i", bed]
    mixwav = os.path.join(work, "mix2.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + ins + ["-filter_complex", graph, "-map", "[aout]",
                    "-ar", str(SR), mixwav], check=True)

    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-stats", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", mixwav,
                            "-c:v", "libx264", "-preset", "veryfast" if fast else "medium", "-crf", "19",
                            "-maxrate", "14M", "-bufsize", "28M", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", out],
                           stdin=subprocess.PIPE)

    # picture timeline
    clips = [("A", s, e, st) for s, e, st in a_shots()] + [("B", s, e, (bs, z)) for s, e, bs, z in BROLL]
    clips.sort(key=lambda c: c[1])
    nfr = int(round(DUR * FPS))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    ci, cur, rb = -1, None, None
    a_state = {"edl": None, "r": None}
    last_img = black
    for f in range(nfr):
        t = (f + 0.5) / FPS
        if t >= VOICE_DUR:
            img = Image.blend(last_img, black, ease((t - VOICE_DUR) / 0.35))
        else:
            while cur is None or t >= cur[2]:
                ci += 1
                cur = clips[ci]
                for r in (rb, a_state["r"]):
                    if r:
                        r.close()
                rb, a_state = None, {"edl": None, "r": None}
                if cur[0] == "B":
                    rb = Reader(pb, cur[3][0] + max(0.0, t - cur[1]), W, H)
            u = (t - cur[1]) / (cur[2] - cur[1])
            if cur[0] == "B":
                img = zoom_crop(rb.next(), 1 + (cur[3][1] - 1) * u, 0.5, 0.5)
            else:
                # A ranges are discontinuous in the source: one reader per EDL range
                idx = max(i for i, o in enumerate(OUT0) if o <= t + 1e-6)
                if a_state["edl"] != idx:
                    if a_state["r"]:
                        a_state["r"].close()
                    a_state = {"edl": idx, "r": Reader(pa, EDL[idx][0] + max(0.0, t - OUT0[idx]), APW, APH)}
                img = zoom_crop(a_state["r"].next(), framing(cur[3], u), 0.5, 0.45 if cur[3] == "close" else 0.42)
            last_img = img
        # transitions
        for T in WHIPS:
            dt = t - T
            if -0.12 < dt < 0.12:
                img = zoom_blur(img, 1 - abs(dt) / 0.12)
        for T in FLASH:
            dt = t - T
            if 0 <= dt < 0.3:
                img = Image.blend(img, Image.new("RGB", (W, H), (255, 250, 240)), 0.7 * (1 - dt / 0.3) ** 2)
        frame = img.convert("RGBA")
        frame.alpha_composite(overlay_frame(t, lines, subs, cache))
        enc.stdin.write(frame.convert("RGB").tobytes())
    enc.stdin.close()
    sys.exit(enc.wait())


if __name__ == "__main__":
    main()
