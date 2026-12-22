#!/usr/bin/env python3
"""Озвучка -> раскладка: python3 align_vo.py VO.(mp3|wav) WORKDIR [макс. длительность]
Находит слова озвучки (GigaAM CTC), режет лишние паузы, пишет WORKDIR/v.wav и montage3/edl_vo.json."""
import difflib, json, os, re, subprocess, sys, wave
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); SR = 48000
# фраза, кусок исходника с той же мыслью, зум, маска
P = [
 ("До этого времени у меня был вопрос:", .33, 2.34, 1.08, ""), ("на каком языке вести свой контент —", 3.88, 5.96, 1.0, ""),
 ("на казахском или на русском?", 8.42, 9.95, 1.16, ""),
 ("Изначально я хотел вести", 10.30, 11.92, 1.05, ""), ("чисто на казахском", 12.13, 13.06, 1.0, ""),
 ("и ориентироваться на казахскоязычную аудиторию.", 13.10, 15.70, 1.0, ""),
 ("Но потом произошли последние события:", 17.38, 19.06, 1.12, ""), ("я уже несколько раз выступил на международной арене —", 21.03, 24.40, 1.04, ""),
 ("в Узбекистане, в Кыргызстане,", 25.72, 27.32, 1.16, ""), ("а недавно в Москве, в России.", 27.60, 30.36, 1.0, ""),
 ("И после этого у меня немного увеличился охват в Инстаграме,", 32.55, 36.76, 1.1, ""), ("именно русскоязычной аудитории,", 37.46, 39.68, 1.16, ""),
 ("потому что во всех этих странах лучше понимают русский язык.", 39.94, 43.66, 1.0, ""),
 ("Теперь я понял:", 44.50, 45.78, 1.12, ""), ("в дальнейшем буду вести так, чтобы всем было понятно.", 46.06, 48.99, 1.0, "grumpy"),
 ("Он недовольный сидит.", 49.05, 50.80, 1.0, "grumpy"), ("Я решил остаться на русском.", 66.68, 68.50, 1.14, ""),
 ("Не скажу, что очень хорошо разговариваю на русском языке,", 68.62, 72.02, 1.04, ""), ("но потихоньку будем улучшать.", 76.20, 78.34, 1.12, ""),
 ("Потому что в нашей сфере, в кофейной индустрии,", 80.16, 82.55, 1.0, ""), ("некоторые термины на казахском звучат", 82.65, 85.50, 1.0, ""),
 ("не то чтобы стрёмно, но непонятно.", 88.16, 90.00, 1.14, ""), ("А на русском — более-менее понятно.", 91.08, 93.15, 1.04, ""),
 ("Даже когда мы выступаем на чемпионатах по кофе,", 93.66, 96.60, 1.12, ""), ("в основном выбираем для выступления русский язык.", 100.80, 103.10, 1.0, ""),
 ("Иншалла,", 105.55, 106.28, 1.1, ""), ("думаю, будет больше разговорного", 106.84, 108.85, 1.1, ""),
 ("и больше обучающего контента об этой сфере.", 109.55, 112.58, 1.0, ""),
 ("И ждём поддержки от вас!", 115.33, 116.75, 1.14, ""), ("А дальше с ним будем играть.", 118.05, 120.05, 1.0, "happy"),
]
def rd(p, sr):
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(b, "<f4").copy()
def words(x16):
    import onnx_asr
    m = onnx_asr.load_model("gigaam-v2-ctc").with_timestamps(); out = []
    for a in np.arange(0, len(x16) / 16000, 10.):
        a0 = max(0, a - 1.5); r = m.recognize(x16[int(a0 * 16000):int((a + 11.5) * 16000)], sample_rate=16000); s, st, la = "", 0, 0
        for c, t in list(zip(r.tokens, r.timestamps)) + [(" ", 0)]:
            if c == " ":
                if s and a <= a0 + st < a + 10: out.append((s, a0 + st, a0 + la))
                s = ""; continue
            if not s: st = t
            s += c; la = t
    return out
def main():
    vo, work = sys.argv[1:3]; maxd = float(sys.argv[3]) if len(sys.argv) > 3 else 59.9
    x, x16 = rd(vo, SR), rd(vo, 16000); W = words(x16)
    n_ = lambda s: re.sub(r"[^а-я]", "", s.lower().replace("ё", "е"))
    T = [(pi, t) for pi, p in enumerate(P) for t in p[0].split()]
    src = [(i, n) for i, (_, t) in enumerate(T) for n in [n_(q) for q in t.split("-")] if n]
    st, en = {}, {}
    sm = difflib.SequenceMatcher(None, [n for _, n in src], [n_(w[0]) for w in W], autojunk=False)
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op != "equal": print("  отличие:", [n for _, n in src[a0:a1]], "->", [w[0] for w in W[b0:b1]])
        for k in range(a0, a1):
            if b1 > b0:
                w = W[min(b1 - 1, b0 + (k - a0))]; i = src[k][0]; st.setdefault(i, w[1]); en[i] = w[2]
    e = np.array([np.sqrt(np.mean(x[i:i + 480] ** 2)) for i in range(0, len(x) - 480, 480)]); on = e > max(.004, np.percentile(e, 90) * .05)
    first = lambda pi: next(i for i, (p, _) in enumerate(T) if p == pi and i in st)
    # границы фраз — середина самой длинной тишины рядом со стыком
    B = [0.]
    for pi in range(1, len(P)):
        f = first(pi); lo = max(en[j] for j in range(f) if j in en) - .05; hi = st[f] + .02
        seg = e[int(lo * 100):max(int(lo * 100) + 1, int(hi * 100))]; B.append(lo + (np.argmin(np.convolve(seg, np.ones(5) / 5, "same")) / 100 if len(seg) else 0))
    B.append(len(x) / SR)
    parts, meta, t = [], [], 0.
    for pi, p in enumerate(P):
        ii = [i for i in range(int(B[pi] * 100), min(int(B[pi + 1] * 100), len(on))) if on[i]]
        a, b = max(B[pi], ii[0] / 100 - .04), min(B[pi + 1], ii[-1] / 100 + .09)
        s = x[int(a * SR):int(b * SR)].copy(); n = int(.01 * SR); s[:n] *= np.linspace(0, 1, n); s[-n:] *= np.linspace(1, 0, n)
        gap = min(B[pi + 1] - b + .0, .26 if p[0][-1] in ".?!" else .09)
        meta.append((t, a, b)); parts += [s, np.zeros(int(max(gap, 0) * SR))]; t += (b - a) + max(gap, 0)
    v = np.concatenate(parts); hold = .7; k = max(1., t / (maxd - hold))
    print(f"озвучка {t:.1f} с, ускорение x{k:.3f}")
    with wave.open(work + "/v_raw.wav", "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes((np.clip(v / max(1, np.abs(v).max()), -1, 1) * 32767).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", work + "/v_raw.wav", "-af", f"atempo={k:.5f}", work + "/v.wav"], check=True)
    tot = t / k; keep, wo = [], []
    for pi, p in enumerate(P):
        o, a, b = meta[pi]; o1 = meta[pi + 1][0] / k if pi + 1 < len(P) else tot; o /= k; d = o1 - o; sp = min((p[2] - p[1]) / ((b - a) / k), (p[2] + .2 - p[1]) / d)
        sp = min(max(sp, .6), 1.45); keep.append([p[1], round(p[1] + d * sp, 3), p[0], p[3], p[4], round(o, 4), round(sp, 4)])
        ix = [i for i, (q, _) in enumerate(T) if q == pi]
        ts = [o + max(0, st[i] - .06 - a) / k if i in st else None for i in ix]; ts[0] = o
        for j in range(len(ts)):
            if ts[j] is None: ts[j] = ts[j - 1] + .12
            if j: ts[j] = max(ts[j], ts[j - 1] + .04)
        wo += [[T[i][1], round(q, 3)] for i, q in zip(ix, ts)]
        print(f"{o:6.2f} x{sp:.2f} {p[0]}")
    json.dump(dict(voice=tot, hold=hold, keep=keep, words=wo), open(HERE + "/edl_vo.json", "w"), ensure_ascii=False, indent=1)
main()
