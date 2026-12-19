# Damir montage

- `output/Damir_montage_final.mp4` — дайын видео (1080x1920, 30 fps, 17 с)
- `reference/ANALYSIS.md` — референсті 0,5 с сайын талдау
- `montage/transcript.json` — түзетілген мәтін, қиюлар, зумдар (мәтінді осы жерде өзгертесіз)
- `montage/build.py` — қайта рендер: `python3 montage/build.py IMG_6076.mov output/out.mp4`
  (керек: ffmpeg, numpy, pillow; шрифт — Montserrat, OFL лицензиясы)

## Монтаж 2 (Vega Natura / латте-арт)
- `output/Damir_montage_2_VegaNatura.mp4` — 1080x1920, 30 fps, 65,8 с
- `reference/ANALYSIS_2.md` — разбор второго референса
- `montage2/edl.json` — какие куски речи оставлены + текст субтитров (правится здесь)
- `montage2/build2.py` — сборка: `python3 montage2/build2.py A.mov B.mp4 WORKDIR out.mp4`
  (в WORKDIR должен лежать `A_chunks.json` из `montage2/`)

## Монтаж 3 (закадровый голос + один исходник)
- `output/Damir_montage_3_VegaNatura.mp4` — 1080x1920, 30 fps, 63 с, без цветокоррекции (исходник iPhone HDR только переведён в обычный SDR, как на телефоне)
- Хук и финальная фраза — живой звук из видео; остальное — закадровый голос, паузы ужаты
- `montage3/edl.json` — куски речи + какие кадры стоят под какими словами (правится здесь)
- `montage3/words.json` — тайминги слов (whisper)
- `montage3/build3.py` — сборка: `python3 montage3/build3.py audio.m4a video.mp4 WORKDIR out.mp4`
  (стиль, музыка и SFX — из `montage2/build2.py`, референс №2)
- Голос чистится нейросетью DeepFilterNet 3 (шум + эхо комнаты): бинарник `deep-filter` с
  github.com/Rikorose/DeepFilterNet/releases, путь в `DEEP_FILTER` или в PATH
