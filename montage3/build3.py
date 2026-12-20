#!/usr/bin/env python3
"""Montage 3 — "slow morning" Instagram story (pancakes + tea).

usage: python3 montage3/build3.py SOURCE.mp4 WORKDIR OUT.mp4
needs: ffmpeg, numpy, pillow; font Montserrat (montage/fonts, OFL)
"""
import json, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "..", "montage", "fonts")
W, H, FPS, SR = 1080, 1920, 30, 44100
SRC_W, SRC_H = 1440, 2560

CFG = json.load(open(os.path.join(HERE, "edl3.json"), encoding="utf-8"))
SEGS = CFG["segments"]
DUR = sum(s["dur"] for s in SEGS)
BPM = CFG["bpm"]


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


# ---------------------------------------------------------------- video
def read_segment(src, s):
    """frames of a segment at output rate; source is 60 fps so speed<=0.5 stays smooth"""
    n_out = int(round(s["dur"] * FPS))
    span = n_out / FPS * s["speed"] + 0.1
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{s['src']:.3f}", "-t", f"{span:.3f}",
                          "-i", src, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE)
    raw = []
    fs = SRC_W * SRC_H * 3
    while True:
        b = p.stdout.read(fs)
        if len(b) < fs:
            break
        raw.append(b)
    p.wait()
    out = []
    for k in range(n_out):
        # source index at 60 fps for output frame k
        si = min(int(round(k / FPS * s["speed"] * 60)), len(raw) - 1)
        out.append(raw[si])
    return out


def frame_at(buf, z, ax, ay):
    img = Image.frombuffer("RGB", (SRC_W, SRC_H), buf)
    cw, ch = SRC_W / z, SRC_H / z
    x0 = min(max(ax * SRC_W - cw / 2, 0), SRC_W - cw)
    y0 = min(max(ay * SRC_H - ch / 2, 0), SRC_H - ch)
    return img.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch))


# ---------------------------------------------------------------- text
def font(sz, bold=False):
    return ImageFont.truetype(os.path.join(FONTS, "Montserrat-Bold.ttf" if bold else "Montserrat-SemiBold.ttf"), sz)


def text_layer(txt, sz, track, alpha, dy, y, bold=False):
    """centered tracked text with soft shadow; alpha 0..1, dy = upward offset in px"""
    f = font(sz, bold)
    widths = [f.getlength(c) for c in txt]
    tw = sum(widths) + track * (len(txt) - 1)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(lay), ImageDraw.Draw(sh)
    x = (W - tw) / 2
    yy = y + dy
    for c, w in zip(txt, widths):
        d.text((x, yy), c, font=f, fill=(255, 249, 240, int(255 * alpha)))
        ds.text((x, yy + 3), c, font=f, fill=(40, 22, 10, int(150 * alpha)))
        x += w + track
    sh = sh.filter(ImageFilter.GaussianBlur(9))
    return Image.alpha_composite(sh, lay)


def titles_for(t, cache):
    layers = []
    for ti in CFG["titles"]:
        a, b = ti["t0"], ti["t1"]
        if not (a - 0.01 <= t <= b):
            continue
        fin = ease((t - a) / 0.55)
        fout = 1 - ease((t - (b - 0.4)) / 0.4)
        al = fin * fout
        dy = round(28 * (1 - fin))
        key = (ti["text"], round(al, 2), dy)
        if key not in cache:
            cache[key] = text_layer(ti["text"], ti["size"], ti["track"], al, dy, ti["y"], ti.get("bold", False))
        layers.append(cache[key])
        for sub in ti.get("sub", []):
            fin2 = ease((t - a - 0.25) / 0.55)
            al2 = fin2 * fout
            dy2 = round(20 * (1 - fin2))
            key2 = (sub["text"], round(al2, 2), dy2)
            if key2 not in cache:
                cache[key2] = text_layer(sub["text"], sub["size"], sub["track"], al2, dy2, sub["y"])
            layers.append(cache[key2])
    return layers


# ---------------------------------------------------------------- audio
rng = np.random.default_rng(7)


def lp(x, fc):
    a = np.exp(-2 * np.pi * fc / SR)
    from scipy.signal import lfilter  # noqa
    return lfilter([1 - a], [1, -a], x)


def keys(freq, d, vel):
    n = int(d * SR)
    t = np.arange(n) / SR
    x = (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(2 * np.pi * 2 * freq * t) * np.exp(-t * 3)
         + 0.12 * np.sin(2 * np.pi * 3 * freq * t) * np.exp(-t * 7))
    env = np.exp(-t * 0.9) * np.minimum(1, t / 0.01) * np.minimum(1, (d - t) / 0.12)
    return vel * x * env * (1 + 0.1 * np.sin(2 * np.pi * 4.5 * t))


def music(total):
    beat = 60 / BPM
    bar = 4 * beat
    n = int(total * SR)
    out = np.zeros(n + SR * 6)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)
    # Fmaj9  Em7  Dm9  Cmaj7  — warm, sunny lo-fi
    prog = [[53, 57, 60, 64, 67], [52, 55, 59, 62], [50, 53, 57, 60, 64], [48, 52, 55, 59]]
    mel = [76, 74, 72, 69, 72, 71, 67, 69]   # soft top-line, 2 notes per bar
    t0, ci = 0.0, 0
    while t0 < total + bar:
        ch = prog[ci % 4]
        for j, m in enumerate(ch):
            s = keys(hz(m), bar * 0.98, 0.16)
            i = int((t0 + j * 0.018) * SR)
            out[i:i + len(s)] += s[: len(out) - i]
        bs = keys(hz(ch[0] - 24), bar * 0.95, 0.5)
        i = int(t0 * SR)
        out[i:i + len(bs)] += bs[: len(out) - i]
        for h in range(2):
            s = keys(hz(mel[(2 * ci + h) % len(mel)]), beat * 1.8, 0.10)
            i = int((t0 + h * 2 * beat + 0.03) * SR)
            out[i:i + len(s)] += s[: len(out) - i]
        for k in range(4):
            i = int((t0 + k * beat) * SR)
            if k in (0, 2) or (k == 3 and ci % 2):
                m = int(0.35 * SR); tt = np.arange(m) / SR
                kick = np.sin(2 * np.pi * (46 + 70 * np.exp(-tt * 28)) * tt) * np.exp(-tt * 10)
                g = 0.7 if k != 3 else 0.4
                out[i:i + m] += g * kick[: len(out) - i]
            if k in (1, 3):
                m = int(0.25 * SR)
                sn = lp(rng.standard_normal(m), 1800) * np.exp(-np.arange(m) / SR * 18)
                out[i:i + m] += 0.30 * sn[: len(out) - i]
            for hh_off in (0, 0.5):
                hi = int((t0 + (k + hh_off) * beat + (0.03 if hh_off else 0)) * SR)
                m = int(0.035 * SR)
                hh = rng.standard_normal(m)
                hh = (hh - lp(hh, 6000)) * np.exp(-np.arange(m) / SR * 90)
                out[hi:hi + m] += (0.07 if hh_off else 0.10) * hh[: len(out) - hi]
        t0 += bar
        ci += 1
    out = lp(out[:n], 3000)
    # vinyl crackle + hiss
    out += 0.004 * lp(rng.standard_normal(n), 1600)
    cr = np.zeros(n)
    idx = rng.integers(0, n, int(total * 9))
    cr[idx] = rng.standard_normal(len(idx)) * 0.08
    out += lp(cr, 4000)
    out /= np.abs(out).max()
    f = np.ones(n)
    fi, fo = int(0.15 * SR), int(1.8 * SR)
    f[:fi] = np.linspace(0, 1, fi)
    f[-fo:] = np.linspace(1, 0, fo) ** 1.6
    return out * f


def swish(d=0.6):
    n = int(d * SR)
    t = np.arange(n) / SR
    pk = 0.35 * d / 0.6
    env = np.where(t < pk, (t / pk) ** 2, np.exp(-(t - pk) / 0.09))
    x = lp(lp(rng.standard_normal(n), 1400), 2500) * env
    return x / np.abs(x).max()


def build_audio(src, path):
    n = int(DUR * SR)
    mix = music(DUR) * 10 ** (-6 / 20)
    sw = swish()
    t = 0.0
    for s in SEGS[:-1]:
        t += s["dur"]
        i = int((t - 0.3) * SR)
        mix[i:i + len(sw)] += 0.10 * sw[: n - i]
    # original ambience (sizzle / pour) under the music, real-time segments only
    amb = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True).stdout
    amb = np.frombuffer(amb, np.float32)
    t = 0.0
    for s in SEGS:
        m = int(s["dur"] * SR)
        if s.get("amb", 0) > 0:
            idx = np.clip((s["src"] * SR + np.arange(m) * s["speed"]).astype(int), 0, len(amb) - 1)
            seg = amb[idx]
            fade = np.minimum(1, np.minimum(np.arange(m), m - np.arange(m)) / (0.08 * SR))
            i = int(t * SR)
            mix[i:i + m] += s["amb"] * seg[: n - i] * fade[: n - i]
        t += s["dur"]
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    mix *= 0.89 / np.abs(mix).max()
    st = (np.stack([mix, mix], 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(st.tobytes())


# ---------------------------------------------------------------- main
def main():
    src, work, out = sys.argv[1:4]
    os.makedirs(work, exist_ok=True)
    wav = os.path.join(work, "audio3.wav")
    build_audio(src, wav)

    grade = ("eq=contrast=1.06:saturation=1.08:gamma=0.98,"
             "colortemperature=temperature=5600:mix=0.35,"
             "curves=r='0/0.03 0.5/0.52 1/1':b='0/0.04 0.5/0.47 1/0.95',"
             "vignette=angle=0.55,noise=alls=5:allf=t,format=yuv420p")
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
                            "-vf", grade, "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                            "-profile:v", "high", "-c:a", "aac", "-b:a", "192k",
                            "-movflags", "+faststart", "-shortest", out], stdin=subprocess.PIPE)
    cache = {}
    t_glob = 0.0
    frames_done = 0
    prev_tail = None
    for si, s in enumerate(SEGS):
        raw = read_segment(src, s)
        n = len(raw)
        z0, z1 = s["zoom"]
        ax0, ay0 = s.get("a0", [0.5, 0.5])
        ax1, ay1 = s.get("a1", [ax0, ay0])
        xf = int(round(s.get("xfade_in", 0) * FPS))
        for k in range(n):
            u = k / max(n - 1, 1)
            e = 0.5 - 0.5 * np.cos(np.pi * u)          # smooth in/out camera move
            z = z0 + (z1 - z0) * e
            # small "settle" punch on hard cuts
            if si > 0 and not xf:
                z *= 1 + 0.045 * (1 - ease(k / (0.35 * FPS)))
            img = frame_at(raw[k], z, ax0 + (ax1 - ax0) * e, ay0 + (ay1 - ay0) * e)
            if xf and k < xf and prev_tail is not None:
                img = Image.blend(prev_tail[k], img, ease((k + 1) / (xf + 1)))
            t = (frames_done + k) / FPS
            base = img.convert("RGBA")
            for lay in titles_for(t, cache):
                base = Image.alpha_composite(base, lay)
            # fade out to warm black at the very end
            if t > DUR - 0.5:
                a = ease((t - (DUR - 0.5)) / 0.5)
                base = Image.blend(base, Image.new("RGBA", (W, H), (18, 10, 6, 255)), a)
            enc.stdin.write(base.convert("RGB").tobytes())
        # tail for dissolve into next segment: continue this shot past its end
        nxt = SEGS[si + 1] if si + 1 < len(SEGS) else None
        if nxt and nxt.get("xfade_in"):
            xn = int(round(nxt["xfade_in"] * FPS))
            ext = dict(s, src=s["src"] + n / FPS * s["speed"], dur=xn / FPS)
            r2 = read_segment(src, ext)
            prev_tail = [frame_at(b, z1, ax1, ay1) for b in r2]
        frames_done += n
        t_glob += s["dur"]
        print(f"segment {si + 1}/{len(SEGS)} done", flush=True)
    enc.stdin.close()
    enc.wait()


if __name__ == "__main__":
    main()
