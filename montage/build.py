#!/usr/bin/env python3
"""Damir montage: cuts, reference-style animated subtitles, lo-fi background, muffled SFX.

usage: python3 build.py SOURCE.mov OUT.mp4 [--preview]
Everything (music, whoosh, mouse click) is synthesized here, no third-party audio.
"""
import json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS, SR = 1080, 1920, 30, 48000
CREAM = (243, 233, 214)

T = json.load(open(os.path.join(HERE, "transcript.json"), encoding="utf-8"))
KEEP = T["keep"]


def src2out(t):
    """map a source timestamp to the edited timeline"""
    acc = 0.0
    for a, b in KEEP:
        if t < a:
            return acc
        if t <= b:
            return acc + t - a
        acc += b - a
    return acc


DUR = sum(b - a for a, b in KEEP)

# ---------------------------------------------------------------- subtitles
BIG = ImageFont.truetype(os.path.join(HERE, "fonts/Montserrat-Bold.ttf"), 70)
SMALL = ImageFont.truetype(os.path.join(HERE, "fonts/Montserrat-SemiBold.ttf"), 40)
BIG_TRACK = -3          # tight letter spacing like the reference
BIG_LEAD = 56           # line step < font size -> lines touch, as in the reference
BIG_TOP = 1370          # big text sits on the dark hoodie, under the chin
SMALL_Y = 1665          # small reading subtitle (~87 % of height, above the Reels caption zone)
IN_T, OUT_T = 0.22, 0.22


def text_img(txt, font, track=0, shadow=(0, 0, 0, 110), blur=7, dy=4):
    asc, desc = font.getmetrics()
    widths = [font.getlength(c) + track for c in txt]
    tw = int(sum(widths) - track) + 1
    pad = 24
    im = Image.new("RGBA", (tw + 2 * pad, asc + desc + 2 * pad), (0, 0, 0, 0))
    fill = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(fill)
    x = pad
    for c, w in zip(txt, widths):
        d.text((x, pad), c, font=font, fill=255)
        x += w
    sh = Image.new("RGBA", im.size, shadow[:3] + (0,))
    sh.putalpha(fill.point(lambda v: v * shadow[3] // 255).filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(sh, (0, dy))
    return im, fill, pad


def big_line(txt):
    im, fill, pad = text_img(txt, BIG, BIG_TRACK, (0, 0, 0, 120), 8, 4)
    col = Image.new("RGBA", im.size, CREAM + (255,))
    col.putalpha(fill)
    im.alpha_composite(col)
    # pre-blurred states for the soft "focus-in" the reference uses
    return [im] + [im.filter(ImageFilter.GaussianBlur(r)) for r in (2, 4, 7)], pad


def small_line(txt):
    im, fill, pad = text_img(txt, SMALL, 0, (0, 0, 0, 200), 5, 3)
    col = Image.new("RGBA", im.size, (255, 255, 255, 255))
    col.putalpha(fill)
    im.alpha_composite(col)
    return im, pad


def ease(x):
    x = min(1, max(0, x))
    return 1 - (1 - x) ** 3


def build_events():
    bigs, smalls, block_starts = [], [], []
    for bi, blk in enumerate(T["blocks"]):
        words = [w for ph in blk["phrases"] for w in ph]
        # big text: lowercase, no punctuation, one word per line; words <=3 letters glue to the next one
        lines, buf = [], []
        for i, (txt, s, e) in enumerate(words):
            clean = txt.lower().strip(",.?!")
            buf.append((clean, s, e))
            if len(clean) > 3 or i == len(words) - 1:
                lines.append((" ".join(b[0] for b in buf), buf[0][1], buf[-1][2]))
                buf = []
        if len(lines) > 1 and len(lines[-1][0]) <= 3:      # short tail word -> glue to previous
            a, b = lines[-2], lines[-1]
            lines[-2:] = [(a[0] + " " + b[0], a[1], b[2])]
        blk_end = src2out(words[-1][2])
        block_starts.append(src2out(words[0][1]))
        n = len(lines)
        for li, (txt, s, e) in enumerate(lines):
            t_in = src2out(s)
            if li + 3 < n:                               # max 3 lines alive: oldest leaves first
                t_out = src2out(lines[li + 3][1])
            else:
                t_out = blk_end + 0.30 + 0.12 * (li - max(0, n - 3))
            stair = 0 if li == 0 else 52                 # ragged stair like the reference
            bigs.append(dict(txt=txt, t_in=t_in, t_out=t_out, slot=li, side=blk["side"], stair=stair, blk=bi, push=li + 3 < n))
        for ph in blk["phrases"]:
            smalls.append([" ".join(w[0] for w in ph), src2out(ph[0][1]), src2out(ph[-1][2])])
    # each small subtitle holds until the next one (no flicker in short gaps)
    for i in range(len(smalls) - 1):
        if smalls[i + 1][1] - smalls[i][2] < 0.4:
            smalls[i][2] = smalls[i + 1][1]
    smalls[-1][2] = DUR
    for b in bigs:
        b["t_out"] = min(b["t_out"], DUR - 0.05)
    return bigs, smalls, block_starts


def render_overlay(pipe, bigs, smalls):
    cache = {}
    for b in bigs:
        b["img"], b["pad"] = big_line(b["txt"])
    for s in smalls:
        s.append(small_line(s[0]))
    nfr = int(round(DUR * FPS))
    for f in range(nfr):
        t = f / FPS
        fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        for b in bigs:
            if t < b["t_in"] or t > b["t_out"] + OUT_T:
                continue
            if t < b["t_in"] + IN_T:
                k = ease((t - b["t_in"]) / IN_T)
            elif t > b["t_out"]:
                k = 1 - ease((t - b["t_out"]) / OUT_T)
            else:
                k = 1.0
            if k <= 0:
                continue
            lvl = min(3, int((1 - k) * 4))
            img = b["img"][lvl]
            if k < 1:
                a = img.getchannel("A").point(lambda v, k=k: int(v * k))
                img = img.copy()
                img.putalpha(a)
            # lines pushed out by newer ones make the rest slide up one row (max 3 rows on screen)
            shift = sum(ease((t - o["t_out"]) / 0.25) for o in bigs
                        if o["blk"] == b["blk"] and o["push"] and o["slot"] < b["slot"] and t > o["t_out"])
            y = BIG_TOP + (b["slot"] - shift) * BIG_LEAD - b["pad"]
            if b["side"] == "L":
                x = 70 + b["stair"] - b["pad"]
            else:
                x = W - 70 - b["stair"] - (img.width - 2 * b["pad"]) - b["pad"]
            fr.alpha_composite(img, (int(x), int(y)))
        for txt, s, e, (img, pad) in smalls:
            if s <= t < e:
                fr.alpha_composite(img, ((W - img.width) // 2, SMALL_Y - pad))
        pipe.write(fr.tobytes())


# ---------------------------------------------------------------- audio synthesis
rng = np.random.default_rng(7)


def onepole_lp(x, fc):
    fc = np.broadcast_to(np.asarray(fc, float), x.shape)
    a = np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a[i]) * x[i] + a[i] * acc
        y[i] = acc
    return y


def whoosh(d=0.7):
    """muffled whoosh: noise through a low, sweeping low-pass (dull, no hiss)"""
    n = int(d * SR)
    t = np.arange(n) / SR
    peak = 0.42
    env = np.where(t < peak, (t / peak) ** 2, np.exp(-(t - peak) / 0.12))
    fc = 250 + 900 * np.where(t < peak, t / peak, np.exp(-(t - peak) / 0.15))
    x = onepole_lp(onepole_lp(rng.standard_normal(n), fc), fc)
    x += 0.4 * np.sin(2 * np.pi * (60 + 40 * t) * t) * env       # body
    x = x * env
    return x / np.abs(x).max()


def click():
    """soft mouse click (press + release), low-passed so it stays 'dull'"""
    n = int(0.12 * SR)
    x = np.zeros(n)
    for off, amp in ((0, 1.0), (int(0.055 * SR), 0.55)):
        m = int(0.012 * SR)
        t = np.arange(m) / SR
        burst = (rng.standard_normal(m) * 0.6 + np.sin(2 * np.pi * 1900 * t)) * np.exp(-t / 0.0018)
        burst += 0.5 * np.sin(2 * np.pi * 420 * t) * np.exp(-t / 0.004)
        x[off:off + m] += amp * burst
    x = onepole_lp(x, 3500)
    return x / np.abs(x).max()


def epiano(freq, d, vel=1.0):
    n = int(d * SR)
    t = np.arange(n) / SR
    x = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t * 3)
         + 0.12 * np.sin(2 * np.pi * 3 * freq * t) * np.exp(-t * 6))
    env = np.exp(-t * 1.3) * np.minimum(1, t / 0.01) * np.minimum(1, (d - t) / 0.08)
    return vel * x * env * (1 + 0.15 * np.sin(2 * np.pi * 4.5 * t))


def lofi(total):
    bpm = 78
    beat = 60 / bpm
    n = int(total * SR)
    out = np.zeros(n + SR * 3)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    chords = [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]]  # Fmaj7 Em7 Dm7 Cmaj7
    bar = 4 * beat
    t0 = 0.0
    ci = 0
    while t0 < total + bar:
        ch = chords[ci % 4]
        for j, m in enumerate(ch):
            s = epiano(hz(m), bar * 0.98, 0.22)
            i = int((t0 + j * 0.012) * SR)
            out[i:i + len(s)] += s[: len(out) - i]
        b = epiano(hz(ch[0] - 24), bar * 0.9, 0.5)
        i = int(t0 * SR)
        out[i:i + len(b)] += b[: len(out) - i]
        for k in range(4):                                   # drums
            tb = t0 + k * beat
            i = int(tb * SR)
            if k in (0, 2) or (k == 3 and ci % 2):
                m = int(0.35 * SR)
                tt = np.arange(m) / SR
                kick = np.sin(2 * np.pi * (45 + 80 * np.exp(-tt * 25)) * tt) * np.exp(-tt * 9)
                off = i if k != 3 else i + int(beat / 2 * SR)
                out[off:off + m] += 0.9 * kick[: len(out) - off]
            if k in (1, 3):
                m = int(0.25 * SR)
                sn = onepole_lp(rng.standard_normal(m), 2200) * np.exp(-np.arange(m) / SR * 18)
                out[i:i + m] += 0.45 * sn[: len(out) - i]
            for h in (0, 0.5):
                hi = int((tb + h * beat + (0.03 if h else 0)) * SR)
                m = int(0.05 * SR)
                hh = rng.standard_normal(m)
                hh = (hh - onepole_lp(hh, 6000)) * np.exp(-np.arange(m) / SR * 70)
                out[hi:hi + m] += 0.12 * hh[: len(out) - hi]
        t0 += bar
        ci += 1
    out = out[:n]
    out = onepole_lp(out, 2600)                              # lo-fi tone
    out += 0.004 * (rng.random(n) < 0.0004) * rng.standard_normal(n) * 40   # vinyl crackle
    out += 0.003 * onepole_lp(rng.standard_normal(n), 1500)
    out /= np.abs(out).max()
    fade = np.ones(n)
    fi, fo = int(0.4 * SR), int(1.2 * SR)
    fade[:fi] = np.linspace(0, 1, fi)
    fade[-fo:] = np.linspace(1, 0, fo)
    return out * fade


def build_bed(block_starts, path):
    n = int(DUR * SR)
    music = lofi(DUR) * 10 ** (-24 / 20)          # well under the voice
    fx = np.zeros(n + SR)
    w = whoosh()
    peak = int(0.42 * SR)
    for c in [src2out(z[0]) for z in T["zoom"][1:]]:          # whoosh lands on each punch-in / cut
        i = int(c * SR) - peak
        fx[max(0, i):i + len(w)] += 0.32 * w[max(0, -i):][: len(fx) - max(0, i)]
    c = click()
    for s in block_starts:                                   # click on each new kinetic-text block
        i = int(s * SR)
        fx[i:i + len(c)] += 0.22 * c[: len(fx) - i]
    bed = music + fx[:n]
    stereo = np.stack([bed, bed], 1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
    import wave
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- main
def main():
    src, out = sys.argv[1], sys.argv[2]
    work = os.path.dirname(os.path.abspath(out))
    bigs, smalls, block_starts = build_events()
    bed = os.path.join(work, "bed.wav")
    build_bed(block_starts, bed)

    # video segments with punch-in zooms between sentences (hides the jump cuts)
    zooms = T["zoom"]
    bounds = sorted({z[0] for z in zooms} | {a for a, b in KEEP} | {b for a, b in KEEP})
    segs = []
    for a, b in zip(bounds, bounds[1:]):
        if any(ka <= a and b <= kb for ka, kb in KEEP):
            z = [zz[1] for zz in zooms if src2out(zz[0]) <= src2out(a) + 1e-6][-1]
            segs.append((a, b, z))
    # 4K HEVC is decoded once into a lighter mezzanine (zoom headroom kept), then read per segment
    proxy = os.path.join(work, "proxy.mkv")
    if not os.path.exists(proxy):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-map", "0:v:0", "-map", "0:a:0",
                        "-vf", f"scale=1440:2560:flags=lanczos,fps={FPS}", "-c:v", "libx264", "-crf", "12",
                        "-preset", "fast", "-c:a", "pcm_s16le", "-ar", str(SR), proxy], check=True)
    inputs, fv, fa = [], [], []
    for i, (a, b, z) in enumerate(segs):
        inputs += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", proxy]
        sw, sh = int(W * z) // 2 * 2, int(H * z) // 2 * 2
        fv.append(f"[{i}:v]setpts=PTS-STARTPTS,scale={sw}:{sh}:flags=lanczos,"
                  f"crop={W}:{H}:{(sw - W) // 2}:{int((sh - H) * 0.85)},setsar=1[v{i}]")
    for j, (a, b) in enumerate(KEEP):
        k = len(segs) + j
        inputs += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", proxy]
        fa.append(f"[{k}:a]asetpts=PTS-STARTPTS,afade=t=in:d=0.012,"
                  f"afade=t=out:st={b - a - 0.02:.3f}:d=0.02[a{j}]")
    ov, bd = len(segs) + len(KEEP), len(segs) + len(KEEP) + 1
    graph = ";".join(fv + fa) + ";"
    graph += "".join(f"[v{i}]" for i in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0,fps={FPS},"
    graph += ("eq=contrast=1.07:saturation=0.90:gamma=0.97,"
              "colorbalance=rs=-0.03:bs=0.04:rh=0.02,vignette=PI/5,unsharp=5:5:0.4[base];")
    graph += f"[base][{ov}:v]overlay=0:0:format=auto,format=yuv420p[vout];"
    graph += "".join(f"[a{i}]" for i in range(len(KEEP))) + f"concat=n={len(KEEP)}:v=0:a=1,"
    graph += ("highpass=f=80,afftdn=nf=-28,acompressor=threshold=-20dB:ratio=3:attack=8:release=120,"
              f"loudnorm=I=-15:TP=-1.5:LRA=7,aresample={SR},atrim=0:{DUR:.3f}[voice];")
    graph += f"[{bd}:a]volume=1.0[bed];[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[aout]"

    cmd = ["ffmpeg", "-v", "error", "-stats", "-y"] + inputs + [
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", bed, "-filter_complex", graph, "-map", "[vout]", "-map", "[aout]",
           "-c:v", "libx264", "-preset", "medium" if "--preview" not in sys.argv else "veryfast",
           "-crf", "19", "-maxrate", "16M", "-bufsize", "32M", "-profile:v", "high", "-c:a", "aac", "-b:a", "192k",
           "-movflags", "+faststart", "-t", f"{DUR:.3f}", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    render_overlay(p.stdin, bigs, smalls)
    p.stdin.close()
    sys.exit(p.wait())


if __name__ == "__main__":
    main()
