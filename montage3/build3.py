#!/usr/bin/env python3
"""Montage 3: Kazakh speech, Russian subtitles, championship cutaways. 1920x1080, 30 fps.

usage: python3 build3.py IMG_6292.mov IMG_6293.mov BROLL.mp4 WORKDIR OUT.mp4
         [--music1 sad.mp3] [--music2 win.mp3]   real tracks (switch exactly at the "drop")
         [--offset1 SEC] [--offset2 SEC]          which second of each track to start from
         [--no-music]                             voice + effects only
No colour grading; the HDR (HLG) cutaways are only converted to normal SDR video.
Without tracks a simple synthesized temporary bed is used.
"""
import argparse, json, os, subprocess, sys, wave
from multiprocessing import Pool
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "montage2"))
from build2 import keys, lp, whoosh, boom                      # shared synth helpers

FONTS = os.path.join(HERE, "..", "montage", "fonts")
W, H, FPS, SR = 1920, 1080, 30, 48000
AW, AH = 2688, 1512                                             # talking-head proxy, headroom for zooms
END = 2.4
VOICE_LUFS = -13.0                                              # loud, clear speech
HALL = 0.0                                                      # live hall sound under cutaways (0.10 = quiet, 0 = off)
GOLD, WHITE = (244, 196, 112), (255, 255, 255)
TX, TCY, TMAX = 96, 520, 720                                    # text column
E = json.load(open(os.path.join(HERE, "edl.json"), encoding="utf-8"))
KEEP, OUT0, _t = E["keep"], [], 0.0
for _, a, b in KEEP:
    OUT0.append(_t)
    _t += round((b - a) * FPS) / FPS                            # frame-exact pieces keep lips in sync
VOICE = _t
DUR = VOICE + END


def s2o(v, t):
    for (kv, a, b), o in zip(KEEP, OUT0):
        if kv == v and a - 0.03 <= t <= b + 0.03:
            return o + min(max(t, a), b) - a
    raise ValueError((v, t))


BROLL = [(s2o(v, s), s2o(v, e), bs, ay) for v, s, e, bs, ay in E["broll"]]
DROP = s2o(*E["drop"])
ZOOMS = [1.20, 1.42, 1.28]


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


# ------------------------------------------------------------------ text
def run_w(p, g, wf, gf, size):
    return (gf if g else wf).getlength(p) + (size * 0.14 if g else 0)


def block_layers(txt):
    size = 74
    while True:
        wf = ImageFont.truetype(os.path.join(FONTS, "Montserrat-Bold.ttf"), size)
        gf = ImageFont.truetype(os.path.join(FONTS, "Caveat-VF.ttf"), int(size * 1.62))
        gf.set_variation_by_axes([650])
        lines = []
        for ln in txt.split("|"):
            runs = [(p, i % 2 == 1) for i, p in enumerate(ln.split("*")) if p]
            lines.append((runs, sum(run_w(p, g, wf, gf, size) for p, g in runs)))
        if max(w for _, w in lines) <= TMAX or size < 40:
            break
        size -= 2
    lead = int(size * 1.28)
    hgt = lead * len(lines)
    pad = 60
    layers = []
    for want in (False, True):
        m = Image.new("L", (TMAX + 2 * pad, hgt + 2 * pad), 0)
        d = ImageDraw.Draw(m)
        for i, (runs, _) in enumerate(lines):
            x, y = pad, pad + i * lead + int(size * 0.95)
            for p, g in runs:
                if g == want:
                    d.text((x, y), p, font=gf if g else wf, fill=255, anchor="ls")
                x += run_w(p, g, wf, gf, size)
        ma = np.asarray(m, np.float32) / 255
        sh = np.asarray(m.filter(ImageFilter.GaussianBlur(9)), np.float32) / 255
        layers.append((ma, np.clip(sh * 1.5, 0, 0.72)))
    return layers, TX - pad, TCY - hgt // 2 - pad


def draw_layer(img, layer, x, y, alpha, color, blur=0, wipe=1.0):
    ma, sh = layer
    if blur > 0.4:
        ma, sh = cv2.GaussianBlur(ma, (0, 0), blur), cv2.GaussianBlur(sh, (0, 0), blur)
    if wipe < 1:                                                # handwritten word is revealed left to right
        cols = np.where(layer[0].max(0) > 0)[0]
        if len(cols):
            edge = cols[0] + (cols[-1] - cols[0] + 60) * wipe
            ramp = np.clip((edge - np.arange(ma.shape[1])) / 60, 0, 1)[None].astype(np.float32)
            ma, sh = ma * ramp, sh * ramp
    h, w = ma.shape
    roi = img[y:y + h, x:x + w].astype(np.float32)
    roi *= 1 - (sh * alpha)[..., None]
    m = (ma * alpha)[..., None]
    img[y:y + h, x:x + w] = (roi * (1 - m) + np.array(color, np.float32) * m).astype(np.uint8)


# ------------------------------------------------------------------ picture
class Reader:
    def __init__(self, path, start, w, h):
        self.w, self.h, self.last = w, h, None
        self.p = subprocess.Popen(["ffmpeg", "-v", "fatal", "-threads", "2", "-ss", f"{max(0, start):.3f}", "-i", path,
                                   "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)

    def next(self):
        buf = self.p.stdout.read(self.w * self.h * 3)
        if len(buf) == self.w * self.h * 3:
            self.last = np.frombuffer(buf, np.uint8).reshape(self.h, self.w, 3)
        return self.last

    def close(self):
        self.p.stdout.close(); self.p.kill(); self.p.wait()


def window(src, x0, y0, cw, ch, ow, oh):
    M = np.array([[cw / ow, 0, x0], [0, ch / oh, y0]], np.float32)
    interp = cv2.INTER_LINEAR if cw / ow < 1.6 else cv2.INTER_AREA
    return cv2.warpAffine(src, M, (ow, oh), flags=interp | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)


def face(src, z):
    cw, ch = AW / z, AH / z
    x0 = min(max(0.565 * AW - 0.68 * cw, 0), AW - cw)           # head on the right, text on the left
    y0 = min(max(0.43 * AH - 0.47 * ch, 0), AH - ch)
    return window(src, x0, y0, cw, ch, W, H)


def bounds(src):
    rows = np.where(src[:, ::20].max((1, 2)) > 40)[0]
    y0, y1 = (rows[0], rows[-1] + 1) if len(rows) else (0, src.shape[0])
    return (0, src.shape[0]) if y1 - y0 > 1850 else (y0 + 3, y1 - 3)


def panel(src, bb, ay, u):
    """championship clip on black, on the right; photos lose their baked-in black bars"""
    y0, y1 = bb
    ph, pw = y1 - y0, src.shape[1]
    ch = min(ph, pw * 4 / 3)
    top = y0 + (ph - ch) * ay
    ow = min(1040, int(H * pw / ch))
    oh = int(ow * ch / pw)
    z = 1 + 0.055 * u
    cw, c2 = pw / z, ch / z
    p = window(src, (pw - cw) / 2, top + (ch - c2) / 2, cw, c2, ow, oh)
    img = np.zeros((H, W, 3), np.uint8)
    x, y = 1372 - ow // 2, (H - oh) // 2
    img[y:y + oh, x:x + ow] = p
    return img


def timeline():
    """cut the output into shots: (start, end, kind, data)"""
    cuts = sorted({round(c * FPS) for c in [0, VOICE] + OUT0 + [x for b in BROLL for x in b[:2]]})
    shots, k, prev_b = [], -1, True
    for a, b in zip(cuts, cuts[1:]):
        mid = (a + b) / 2 / FPS
        br = next((x for x in BROLL if x[0] <= mid < x[1]), None)
        if br:
            shots.append((a, b, "B", (br, round(br[0] * FPS))))
        elif b > a:
            i = max(j for j, o in enumerate(OUT0) if o <= mid)
            if round(OUT0[i] * FPS) == a or shots[-1][2] == "B":
                k += 1
            shots.append((a, b, "F", (i, ZOOMS[k % 3])))
    return shots


def render(job):
    f0, f1, work, out = job
    shots, subs = timeline(), []
    for v, s, e, txt in E["subs"]:
        subs.append((s2o(v, s), s2o(v, e), txt))
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                            "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "medium",
                            "-threads", "2", "-crf", "18", "-maxrate", "16M", "-bufsize", "32M", "-pix_fmt", "yuv420p",
                            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", out], stdin=subprocess.PIPE)
    cur, rd, bb, cache, last = None, None, None, {}, None
    if f0 >= round(VOICE * FPS):
        raise ValueError("chunk starts in the end card")
    for f in range(f0, f1):
        t = f / FPS
        sh = next((s for s in shots if s[0] <= f < s[1]), None)
        if sh:
            if sh is not cur:
                if rd:
                    rd.close()
                cur, bb = sh, None
                if sh[2] == "F":
                    v, a, _ = KEEP[sh[3][0]]
                    rd = Reader(os.path.join(work, v + ".mkv"), a + t - OUT0[sh[3][0]], AW, AH)
                else:
                    rd = Reader(os.path.join(work, "B.mkv"), sh[3][0][2] + (f - sh[3][1]) / FPS, 1080, 1920)
            src, u = rd.next(), (f - sh[0]) / max(1, sh[1] - sh[0])
            if sh[2] == "F":
                img = face(src, sh[3][1] + 0.05 * u)
            else:
                bb = bb or bounds(src)
                img = panel(src, bb, sh[3][0][3], u)
            last = img
            img = img.copy()
        else:                                                   # ending: last shot dims, question stays
            k = ease((t - VOICE) / 0.6)
            img = (last * (1 - 0.72 * k)).astype(np.uint8)
        d = t - DROP
        if 0 <= d < 0.35:                                       # flash on the first victory
            img = cv2.addWeighted(img, 1 - 0.75 * (1 - d / 0.35) ** 2, np.full_like(img, 255), 0.75 * (1 - d / 0.35) ** 2, 0)
        for s, e, txt in subs:
            if s <= t < e:
                if txt not in cache:
                    cache[txt] = block_layers(txt)
                (white, gold), x, y = cache[txt]
                p, a_out = ease((t - s + 0.03) / 0.22), min(1.0, (e - t) / 0.10)
                draw_layer(img, white, x, y, p * a_out, WHITE, 6 * (1 - p))
                draw_layer(img, gold, x, y, a_out, GOLD, 0, min(1.0, max(0.0, (t - s - 0.08) / 0.38)))
        if t >= VOICE:
            if "__end" not in cache:
                cache["__end"] = block_layers("А какая *цель*|у тебя?")
            (white, gold), x, y = cache["__end"]
            p, o = ease((t - VOICE - 0.25) / 0.4), min(1.0, (DUR - t) / 0.4)
            draw_layer(img, white, x, y, p * o, WHITE, 6 * (1 - p))
            draw_layer(img, gold, x, y, o, GOLD, 0, min(1.0, max(0.0, (t - VOICE - 0.45) / 0.5)))
            img = (img * o).astype(np.uint8)
        enc.stdin.write(img.tobytes())
    if rd:
        rd.close()
    enc.stdin.close()
    if enc.wait():
        raise RuntimeError("encode failed")
    return out


# ------------------------------------------------------------------ sound
def temp_music():
    """original stand-in: quiet organ-like arpeggios -> energetic claps and piano stabs at the drop"""
    n = int(DUR * SR)
    out, rng = np.zeros(n + 4 * SR), np.random.default_rng(3)
    hz = lambda m: 440 * 2 ** ((m - 69) / 12)

    def put(sig, t, g):
        i = int(t * SR)
        if 0 <= i < n:
            out[i:i + len(sig)] += g * sig[:len(out) - i]
    step, bar = 0.30, 3.6
    t, c = 0.0, 0
    while t < DROP - 0.8:                                       # part 1
        ch = [[50, 57, 62, 65], [46, 53, 58, 65], [53, 57, 60, 69], [48, 55, 64, 67]][c % 4]
        put(keys(hz(ch[0] - 12), bar, 1), t, 0.35)
        for k in range(12):
            if t + k * step < DROP - 0.8:
                put(keys(hz(ch[[1, 2, 3][k % 3]] + (12 if k % 6 > 2 else 0)), 1.4, 1), t + k * step, 0.10 + 0.10 * t / DROP)
        t += bar; c += 1
    out[int((DROP - 0.35) * SR):] = 0
    f = int(0.5 * SR); i = int((DROP - 0.35) * SR)
    out[i - f:i] *= np.linspace(1, 0, f)
    beat, t, k = 60 / 140, DROP, 0
    m = int(0.3 * SR); tt = np.arange(m) / SR
    kick = np.sin(2 * np.pi * (48 + 90 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 11)
    ns = rng.standard_normal(m); clap = (lp(ns, 4500) - lp(ns, 900)) * np.exp(-tt * 24)
    while t < VOICE + 0.4:                                      # part 2
        ch = [[45, 57, 60, 64], [41, 57, 60, 65], [48, 55, 60, 64], [43, 55, 59, 62]][(k // 4) % 4]
        put(kick, t, 0.8 if k % 2 == 0 else 0.45)
        if k % 2:
            put(clap, t, 0.7)
        if k % 4 == 0:
            put(keys(hz(ch[0] - 12), beat * 3.8, 1), t, 0.45)
        for off in ((0, 0.75) if k % 2 == 0 else (0.5,)):
            for note in ch[1:]:
                put(keys(hz(note), beat * 0.9, 1), t + off * beat, 0.16)
        t += beat; k += 1
    out = lp(out[:n], 5000)
    out /= np.abs(out).max()
    fo = int(2.2 * SR); out[-fo:] *= np.linspace(1, 0, fo)
    return np.stack([out, out], 1) * 0.5


def load(path, offset, dur):
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(offset), "-i", path, "-t", f"{dur:.3f}", "-af",
                        "loudnorm=I=-15:TP=-1.5", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], stdout=subprocess.PIPE, check=True)
    return np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(np.float64)


def denoise(x):
    """RNNoise with 5% of the original kept, so pauses do not drop into dead silence"""
    from pyrnnoise import RNNoise
    g = 0.7 / (np.abs(x).max() + 1e-9)
    pcm = (x * g * 32767).astype(np.int16)
    y = np.concatenate([np.asarray(f).reshape(-1) for _, f in RNNoise(sample_rate=SR).denoise_chunk(pcm[None, :], partial=True)])
    y = np.roll(y.astype(np.float32) / 32767, -960)[:len(x)]        # the model answers 20 ms late
    return 0.95 * np.pad(y, (0, len(x) - len(y))) + 0.05 * x * g


def voice_track(work):
    """voice pieces, cleaned and levelled as one track"""
    raw = {}
    for v in "AM":
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(work, v + ".wav"), "-f", "f32le", "-"], stdout=subprocess.PIPE, check=True)
        raw[v] = denoise(np.frombuffer(r.stdout, np.float32))
        raw[v] /= np.percentile(np.abs(raw[v]), 99) * 3          # same level for both videos
    x, f = np.zeros(int(DUR * SR), np.float32), int(0.02 * SR)
    for (v, a, b), o in zip(KEEP, OUT0):
        L = int(round((b - a) * FPS) / FPS * SR)
        s = raw[v][int(a * SR):int(a * SR) + L].copy()
        s[:f] *= np.linspace(0, 1, f); s[-f:] *= np.linspace(1, 0, f)
        i = int(round(o * SR)); x[i:i + len(s)] += s
    p = os.path.join(work, "voice.f32"); x.tofile(p)
    base = ["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", p, "-af"]
    af = "equalizer=f=3200:t=q:w=1.2:g=2.5,acompressor=threshold=-20dB:ratio=2.5:attack=5:release=150"
    log = subprocess.run(base + [af + ",ebur128", "-f", "null", "-"], stderr=subprocess.PIPE, check=True, text=True).stderr
    lufs = float(log[log.rindex("I:") + 2:].split()[0])
    gain = VOICE_LUFS - lufs                                    # one fixed gain: pauses are not pumped up
    r = subprocess.run(base + [f"{af},volume={gain:.2f}dB,alimiter=limit=0.84:attack=3:release=60:level=0:latency=1",
                               "-f", "f32le", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
    y = np.frombuffer(r.stdout, np.float32)[:len(x)].astype(np.float64)
    return np.pad(y, (0, len(x) - len(y)))


def mix(work, a, path):
    n = int(DUR * SR)
    v = voice_track(work)
    fx = np.zeros(n + 2 * SR)

    def put(sig, t, g):
        i = max(0, int(t * SR)); fx[i:i + len(sig)] += g * sig[:len(fx) - i]
    for t in (s2o("A", 5.08), s2o("A", 22.0), s2o("A", 47.22), s2o("A", 56.32), s2o("A", 67.40), s2o("M", 3.68)):
        put(whoosh(), t - 0.40, 0.22)
    put(whoosh(), DROP - 0.45, 0.35); put(boom(), DROP - 0.02, 0.45)
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(work, "B.wav"), "-f", "f32le", "-"], stdout=subprocess.PIPE, check=True)
    amb = np.frombuffer(r.stdout, np.float32)
    for s, e, bs, _ in BROLL:                                   # live hall sound
        c = amb[int(bs * SR):int((bs + e - s) * SR)].astype(np.float64).copy()
        k = min(len(c) // 2, int(0.12 * SR)); c[:k] *= np.linspace(0, 1, k); c[-k:] *= np.linspace(1, 0, k)
        put(c, s, HALL)
    out = np.stack([v, v], 1) + fx[:n, None]
    if not a.no_music:
        if a.music1 or a.music2:
            m = np.zeros((n, 2)); i = int(DROP * SR); g = int(0.30 * SR)
            if a.music1:
                x = load(a.music1, a.offset1, DROP - 0.15); x = x[:i]
                x[-g:] *= np.linspace(1, 0, g)[:, None]; m[:len(x)] = x
            if a.music2:
                x = load(a.music2, a.offset2, DUR - DROP)[:n - i]; m[i:i + len(x)] = x
            fo = int(2.2 * SR); m[-fo:] *= np.linspace(1, 0, fo)[:, None]
        else:
            m = temp_music()
        # duck the music under speech
        env = lp(np.abs(v), 4); env = np.clip(env / (np.percentile(env, 90) + 1e-9), 0, 1)
        duck = 10 ** ((-14 - 6 * env) / 20)
        out += m * duck[:, None]
    pk = np.abs(out).max()
    out = np.tanh(out * 1.05) if pk > 0.95 else out
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes((np.clip(out, -0.97, 0.97) * 32767).astype("<i2").tobytes())


HLG = ("zscale=tin=arib-std-b67:min=bt2020nc:pin=bt2020:t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,"
       "tonemap=mobius:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")


def proxies(srcs, work):
    ps = []
    for v, src in zip("AMB", srcs):
        mk, wv = os.path.join(work, v + ".mkv"), os.path.join(work, v + ".wav")
        if not os.path.exists(mk):
            vf = f"fps={FPS}," + (HLG if v == "B" else f"scale={AW}:{AH}:flags=lanczos,format=yuv420p")
            ps.append(subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-vf", vf, "-c:v", "libx264", "-crf", "14",
                                        "-preset", "ultrafast", "-g", "15", "-colorspace", "bt709", mk]))
        if not os.path.exists(wv):
            ps.append(subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-i", src, "-vn", "-ac", "1", "-ar", str(SR)]
                                       + ([] if v == "B" else ["-af", "highpass=f=85"]) + ["-c:a", "pcm_f32le", wv]))
    if any([p.wait() for p in ps]):
        sys.exit("proxy failed")


def write_srt(path):
    ts = lambda t: "%02d:%02d:%02d,%03d" % (t // 3600, t // 60 % 60, t % 60, round(t % 1 * 1000) % 1000)
    with open(path, "w", encoding="utf-8") as fh:
        for i, (v, s, e, txt) in enumerate(E["subs"], 1):
            fh.write(f"{i}\n{ts(s2o(v, s))} --> {ts(s2o(v, e))}\n{txt.replace('*', '').replace('|', ' ')}\n\n")


def main():
    ap = argparse.ArgumentParser()
    for x in ("a", "m", "b", "work", "out"):
        ap.add_argument(x)
    ap.add_argument("--music1"); ap.add_argument("--music2"); ap.add_argument("--no-music", action="store_true")
    ap.add_argument("--offset1", type=float, default=0); ap.add_argument("--offset2", type=float, default=0)
    ap.add_argument("--reuse-picture", action="store_true", help="only rebuild the sound")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    proxies((a.a, a.m, a.b), a.work)
    print(f"duration {DUR:.2f}s, voice ends {VOICE:.2f}s, music switches at {DROP:.2f}s", flush=True)
    pic = os.path.join(a.work, "picture.mp4")
    if not (a.reuse_picture and os.path.exists(pic)):
        nf, nv = round(DUR * FPS), round(VOICE * FPS)
        edges = [round(nv * i / 4) for i in range(4)] + [nf]
        jobs = [(x, y, a.work, os.path.join(a.work, f"part{i}.mp4")) for i, (x, y) in enumerate(zip(edges, edges[1:]))]
        with Pool(4) as p:
            parts = p.map(render, jobs)
        lst = os.path.join(a.work, "parts.txt")
        open(lst, "w").write("".join(f"file '{os.path.abspath(x)}'\n" for x in parts))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", pic], check=True)
    write_srt(os.path.splitext(a.out)[0] + ".srt")
    wav = os.path.join(a.work, "mix.wav")
    mix(a.work, a, wav)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", pic, "-i", wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", "-shortest", a.out], check=True)


if __name__ == "__main__":
    main()
