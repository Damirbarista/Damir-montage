#!/usr/bin/env python3
"""Montage 3: voiceover (A) + one video (V) with B-roll matched to the words.

usage: python3 build3.py AUDIO.m4a VIDEO.mp4 WORKDIR OUT.mp4 [--fast]
Plan lives in edl.json (voice pieces + shots), word timings in words.json.
No colour grading: the picture is the source as shot, only cropped/zoomed to 1080x1920.
Graphics, music and SFX reuse the montage 2 code (reference №2 style).
"""
import json, os, shutil, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "montage2"))
import build2 as M2                                   # noqa: E402  (helpers: text, frame, sfx, music, readers)
from build2 import (W, H, FPS, SR, CREAM, text_img, ease, draw_progress, whoosh, click, boom,
                    music, Reader, zoom_crop, zoom_blur)

FONTS = os.path.join(HERE, "..", "montage", "fonts")
HIW, HIH = 1620, 2880                                 # hi-res proxy for the talking-head (sync) parts
# the iPhone source is HDR (HLG / Dolby Vision, BT.2020): convert it to normal SDR BT.709 so it looks as on the
# phone. This is only the standard HDR->SDR conversion, not a grade (no contrast / saturation / tint changes).
HDR2SDR = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
PLAN = json.load(open(os.path.join(HERE, "edl.json"), encoding="utf-8"))
WORDS = json.load(open(os.path.join(HERE, "words.json"), encoding="utf-8"))
VOICE = PLAN["voice"]

# ---------------------------------------------------------------- output layout of the voice pieces
OUT0, _t = [], 0.0
for p in VOICE:
    _t += p["gap"]
    OUT0.append(_t)
    _t += p["b"] - p["a"]
VOICE_DUR = _t
END_CARD = 2.6
DUR = VOICE_DUR + END_CARD
HOOK, ENDV = 0, len(VOICE) - 1
O_A = OUT0[1]                                         # voiceover starts
O_E = OUT0[ENDV]                                      # final sync piece starts


def a2o(src):
    """voiceover source second -> output second (a second in a removed pause maps to the next kept piece)"""
    for p, o in zip(VOICE, OUT0):
        if p["src"] != "A":
            continue
        if src < p["a"] - 1e-6:
            return o
        if src <= p["b"] + 1e-6:
            return o + src - p["a"]
    raise ValueError(src)


# ---------------------------------------------------------------- picture plan
def build_clips():
    """(out_s, out_e, proxy, src_start, z0, z1, ax, ay)"""
    clips = []
    h = VOICE[HOOK]
    clips.append((0.0, O_A, "hi", h["a"], 1.0, 1.06, 0.5, 0.40))
    shots = PLAN["shots"]
    a_end = [p for p in VOICE if p["src"] == "A"][-1]["b"]
    for i, (sa, vs, z, *_ ) in enumerate(shots):
        s = a2o(sa)
        e = a2o(shots[i + 1][0]) if i + 1 < len(shots) else O_E
        if i == 0:
            s = O_A
        if i + 1 == len(shots):
            e = O_E
        clips.append((s, e, "lo", vs, 1.0, z, 0.5, 0.5))
    # final sync piece: wide -> close on "Это то, что я люблю" -> mid on "Теперь"
    p = VOICE[ENDV]
    cuts = [p["a"], 96.98, 98.55, p["b"]]
    frames = [(1.0, 1.05, 0.5, 0.40), (1.48, 1.52, 0.42, 0.50), (1.18, 1.14, 0.5, 0.38)]
    for (s, e), f in zip(zip(cuts, cuts[1:]), frames):
        clips.append((O_E + s - p["a"], O_E + e - p["a"], "hi", s, *f))
    return clips


CLIPS = build_clips()
WHIPS = [O_A, O_E] + [a2o(s) for s in PLAN["whip_shots"]]
FLASH = [a2o(s) for s in PLAN["flash_shots"]]
INNER_CUTS = [O_E + 96.98 - VOICE[ENDV]["a"], O_E + 98.55 - VOICE[ENDV]["a"]]   # punch-in cuts with a soft whoosh


# ---------------------------------------------------------------- text (same look as montage 2)
BIG = ImageFont.truetype(os.path.join(FONTS, "Montserrat-Bold.ttf"), 60)
SMALL = ImageFont.truetype(os.path.join(FONTS, "Montserrat-SemiBold.ttf"), 42)
END_F = ImageFont.truetype(os.path.join(FONTS, "Montserrat-Bold.ttf"), 76)


def word_times(p):
    toks = p["text"].split()
    a, b = p["a"], p["b"]
    src = [w for w in WORDS[p["src"]] if a - 0.02 <= (w["s"] + w["e"]) / 2 <= b + 0.02]
    if len(src) == len(toks):
        return [(t, max(a, w["s"]), min(b, w["e"])) for t, w in zip(toks, src)]
    # different tokenisation: spread the words over the spoken span by length
    s0 = max(a, src[0]["s"]) if src else a
    e0 = min(b, src[-1]["e"]) if src else b
    L = sum(len(t) + 2 for t in toks)
    out, acc = [], s0
    for t in toks:
        d = (e0 - s0) * (len(t) + 2) / L
        out.append((t, acc, acc + d))
        acc += d
    return out


def build_text():
    words = []
    for p, o in zip(VOICE, OUT0):
        for t, s, e in word_times(p):
            words.append([t, o + s - p["a"], o + e - p["a"]])
    # small bottom subtitles: <=4 words / ~22 chars, break after punctuation
    subs, cur = [], []
    for w in words:
        cur.append(w)
        txt = " ".join(x[0] for x in cur)
        if w[0][-1] in ".,?!:—" or len(cur) >= 4 or len(txt) > 22:
            subs.append([txt, cur[0][1], cur[-1][2]]); cur = []
    if cur:
        subs.append([" ".join(x[0] for x in cur), cur[0][1], cur[-1][2]])
    for i in range(len(subs) - 1):
        if subs[i + 1][1] - subs[i][2] < 0.5:
            subs[i][2] = subs[i + 1][1]
    subs[-1][2] = VOICE_DUR + 0.2
    # kinetic blocks: end at sentence end (or 7 words); alternate top-left / top-right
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
            clean = t.lower().strip(",.?!:—").strip()
            if not clean:
                continue
            buf.append((clean, s, e))
            if len(clean) > 3 or i == len(blk) - 1 or len(" ".join(x[0] for x in buf)) >= 9:
                lines.append((" ".join(x[0] for x in buf), buf[0][1], buf[-1][2])); buf = []
        if buf:
            lines.append((" ".join(x[0] for x in buf), buf[0][1], buf[-1][2]))
        if len(lines) > 1 and len(lines[-1][0]) <= 3:
            p_, q = lines[-2], lines[-1]
            lines[-2:] = [(p_[0] + " " + q[0], p_[1], q[2])]
        n = len(lines)
        blk_end = blk[-1][2]
        block_starts.append(blk[0][1])
        side = "L" if bi % 2 == 0 else "R"
        for li, (txt, s, e) in enumerate(lines):
            t_out = lines[li + 3][1] if li + 3 < n else blk_end + 0.35 + 0.12 * (li - max(0, n - 3))
            lines_out.append(dict(txt=txt, t_in=s, t_out=min(t_out, VOICE_DUR), slot=li, blk=bi,
                                  push=li + 3 < n, side=side))
    for b in lines_out:
        if b["blk"] + 1 < len(block_starts):
            b["t_out"] = min(b["t_out"], block_starts[b["blk"] + 1] - 0.05)
    return lines_out, subs, block_starts


def overlay_frame(t, lines, subs, cache):
    # the montage 2 renderer reads VOICE_DUR / DUR from its module: point them at this timeline
    M2.VOICE_DUR, M2.DUR = VOICE_DUR, DUR
    return M2.overlay_frame(t, lines, subs, cache)


# ---------------------------------------------------------------- audio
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
        put(w, t - 0.40, 0.28)
    for t in INNER_CUTS:
        put(w, t - 0.40, 0.10)
    c = click()
    for t in block_starts[1::2]:
        put(c, t, 0.14)
    for t in FLASH:
        put(boom(), t - 0.02, 0.30)
    put(w, VOICE_DUR - 0.25, 0.22)
    mix = bed + fx[:n]
    st = (np.clip(np.stack([mix, mix], 1), -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR); wf.writeframes(st.tobytes())


def run(cmd):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + cmd, check=True)


def neural_clean(src, dst, ss=None, t=None):
    """speech enhancement with DeepFilterNet 3 (removes noise and most of the room echo, keeps the voice).
    Uses the standalone `deep-filter` binary (github.com/Rikorose/DeepFilterNet releases), path in $DEEP_FILTER
    or on PATH; without it falls back to ffmpeg's afftdn."""
    raw = dst + ".in.wav"
    cut = (["-ss", f"{ss:.3f}", "-t", f"{t:.3f}"] if ss is not None else [])
    run(cut + ["-i", src, "-vn", "-ar", "48000", "-ac", "1", raw])
    exe = os.environ.get("DEEP_FILTER") or shutil.which("deep-filter")
    if exe:
        od = dst + ".df"
        subprocess.run([exe, "-D", "--pf", "-o", od, raw], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.replace(os.path.join(od, os.path.basename(raw)), dst)
        os.rmdir(od)
    else:
        print("deep-filter not found: falling back to afftdn", file=sys.stderr)
        run(["-i", raw, "-af", "afftdn=nf=-30", dst])
    os.remove(raw)


AMBIENCE = False      # room tone of the championship under its B-roll: off, only clean voice + music + SFX

VOICE_POLISH = ("highpass=f=80,equalizer=f=250:t=q:w=1.0:g=-1.5,equalizer=f=3500:t=q:w=1.2:g=1.5,"
                "acompressor=threshold=-20dB:ratio=3:attack=6:release=120,loudnorm=I=-15:TP=-1.5:LRA=7")


def build_audio(a_src, v_src, work, block_starts):
    # voiceover: neural clean as a whole, then the same polish so its level is even
    a_df = os.path.join(work, "A_df.wav")
    neural_clean(a_src, a_df)
    a_clean = os.path.join(work, "A_clean.wav")
    run(["-i", a_df, "-af", VOICE_POLISH, "-ar", str(SR), "-ac", "1", a_clean])
    ins, fa, k = [], [], 0
    for i, (p, o) in enumerate(zip(VOICE, OUT0)):
        d = p["b"] - p["a"]
        if p["src"] == "A":
            ins += ["-ss", f"{p['a']:.3f}", "-t", f"{d:.3f}", "-i", a_clean]
            chain = ""
        else:
            # camera sound of the sync pieces: neural clean of the piece (+0.5 s margins), same polish
            v_df = os.path.join(work, f"V_df_{i}.wav")
            neural_clean(v_src, v_df, p["a"] - 0.5, d + 1.0)
            ins += ["-i", v_df]
            chain = VOICE_POLISH + f",aresample={SR},atrim=0.5:{0.5 + d:.3f},"
        fa.append(f"[{k}:a]{chain}asetpts=PTS-STARTPTS,aformat=sample_rates={SR}:channel_layouts=mono,"
                  f"afade=t=in:d=0.015,afade=t=out:st={d - 0.02:.3f}:d=0.02,"
                  f"adelay={int(o * 1000)}|{int(o * 1000)}[v{i}]")
        k += 1
    # quiet room tone of the championship under its B-roll (crowd, machines)
    amb = []
    for (s, e, prox, vs, *_r) in CLIPS:
        if AMBIENCE and prox == "lo" and vs >= 102.8:
            ins += ["-ss", f"{vs:.3f}", "-t", f"{e - s:.3f}", "-i", v_src]
            fa.append(f"[{k}:a]asetpts=PTS-STARTPTS,aresample={SR},aformat=channel_layouts=mono,"
                      f"highpass=f=150,lowpass=f=6000,"
                      f"afade=t=in:d=0.12,afade=t=out:st={max(0, e - s - 0.15):.3f}:d=0.15,"
                      f"volume=0.10,adelay={int(s * 1000)}|{int(s * 1000)}[m{len(amb)}]")
            amb.append(f"[m{len(amb)}]")
            k += 1
    bed = os.path.join(work, "bed3.wav")
    build_fx_bed(block_starts, bed)
    ins += ["-i", bed]
    nv = len(VOICE)
    graph = ";".join(fa) + ";"
    graph += "".join(f"[v{i}]" for i in range(nv)) + f"amix=inputs={nv}:normalize=0[voice];"
    if amb:
        graph += "".join(amb) + f"amix=inputs={len(amb)}:normalize=0[amb];"
    graph += (f"[voice]{'[amb]' if amb else ''}[{k}:a]amix=inputs={3 if amb else 2}:duration=longest:normalize=0,"
              f"atrim=0:{DUR:.3f},alimiter=limit=0.95[aout]")
    mixwav = os.path.join(work, "mix3.wav")
    run(ins + ["-filter_complex", graph, "-map", "[aout]", "-ar", str(SR), "-ac", "2", mixwav])
    return mixwav


# ---------------------------------------------------------------- main
def main():
    a_src, v_src, work, out = sys.argv[1:5]
    fast = "--fast" in sys.argv
    os.makedirs(work, exist_ok=True)
    lo = os.path.join(work, "V_proxy.mkv")
    if not os.path.exists(lo):
        run(["-i", v_src, "-vf", f"fps={FPS},{HDR2SDR},scale={W}:{H}:flags=lanczos", "-c:v", "libx264", "-crf", "14",
             "-preset", "fast", "-c:a", "pcm_s16le", "-ar", str(SR), "-ac", "1", lo])
    hi = {}
    for name, s, e in (("hook", VOICE[HOOK]["a"] - 0.5, VOICE[HOOK]["a"] + O_A + 0.5),
                       ("end", VOICE[ENDV]["a"] - 0.5, VOICE[ENDV]["b"] + 0.5)):
        path = os.path.join(work, f"hi_{name}.mkv")
        if not os.path.exists(path):
            run(["-ss", f"{s:.3f}", "-t", f"{e - s:.3f}", "-i", v_src, "-an",
                 "-vf", f"fps={FPS},{HDR2SDR},scale={HIW}:{HIH}:flags=lanczos", "-c:v", "libx264", "-crf", "13",
                 "-preset", "fast", path])
        hi[name] = (path, s)

    lines, subs, block_starts = build_text()
    cache = {}
    for b in lines:
        if b["txt"] not in cache:
            im, pad, tw = text_img(b["txt"], BIG, -2, CREAM, 170, 9)
            cache[b["txt"]] = ([im] + [im.filter(ImageFilter.GaussianBlur(r)) for r in (2, 4, 7)], pad, tw)
    subs = [[t, s, e, *text_img(t, SMALL, 0, (255, 255, 255), 220, 6)[:2]] for t, s, e in subs]
    cache["__end"] = [text_img(t, END_F, -2, CREAM, 0, 1) for t in PLAN["end_card"]]

    mixwav = build_audio(a_src, lo, work, block_starts)

    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-stats", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", mixwav,
                            "-c:v", "libx264", "-preset", "veryfast" if fast else "medium", "-crf", "19",
                            "-maxrate", "14M", "-bufsize", "28M", "-pix_fmt", "yuv420p",
                            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", out],
                           stdin=subprocess.PIPE)
    nfr = int(round(DUR * FPS))
    black = Image.new("RGB", (W, H), (0, 0, 0))
    ci, cur, rd = -1, None, None
    last_img = black
    for f in range(nfr):
        t = (f + 0.5) / FPS
        if t >= VOICE_DUR:
            img = Image.blend(last_img, black, ease((t - VOICE_DUR) / 0.35))
        else:
            while cur is None or t >= cur[1]:
                ci += 1
                cur = CLIPS[ci]
                if rd:
                    rd.close()
                s, e, prox, vs = cur[:4]
                if prox == "lo":
                    rd = Reader(lo, vs + max(0.0, t - s), W, H)
                else:
                    path, h0 = hi["hook"] if ci == 0 else hi["end"]
                    rd = Reader(path, vs - h0 + max(0.0, t - s), HIW, HIH)
            s, e, prox, vs, z0, z1, ax, ay = cur
            u = (t - s) / (e - s)
            img = zoom_crop(rd.next(), z0 + (z1 - z0) * u, ax, ay)
            last_img = img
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
