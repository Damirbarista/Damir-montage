#!/usr/bin/env python3
"""Исходный звук без обработки: EDL=../montage4/edl.json python3 orig_audio.py A.mov ROLIK.mp4 OUT.mp4
Только склейки (стерео, как в исходнике) и одна общая громкость; картинка копируется без пересжатия."""
import os, subprocess, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build3 as B
src, vid, out = sys.argv[1:4]; SR = 48000
x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-map", "0:a:0", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                                 capture_output=True, check=True).stdout, "<f4").reshape(-1, 2)
assert B.SPD == 1.0
v = np.zeros((int(B.DUR * SR), 2), np.float32); n = int(.010 * SR); f = np.linspace(0, 1, n)[:, None]
for i, (k, o) in enumerate(zip(B.K, B.OUT0)):
    end = k[1] + (B.E["hold"] if i == len(B.K) - 1 else 0)          # в конце — живой хвост записи, без обрыва
    s = x[int(k[0] * SR):int(end * SR)].copy(); m = n if i < len(B.K) - 1 else int(.35 * SR)
    s[:n] *= f; s[-m:] *= np.linspace(1, 0, m)[:, None]
    j = int(o * SR); s = s[:len(v) - j]; v[j:j + len(s)] += s
pk = np.abs(v).max(); g = min(10 ** (-1 / 20) / pk, 10 ** (14 / 20))
print(f"пик {20 * np.log10(pk):.1f} дБ, громкость {20 * np.log10(g):+.1f} дБ")
raw = tempfile.mktemp(suffix=".f32"); (v * g).astype("<f4").tofile(raw)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", raw, "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", "-shortest", out], check=True)
os.remove(raw)
