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

## Монтаж 3 (Vega Natura / три вида молока)
- `output/Damir_montage_3_VegaNatura.mp4` — 1080x1920, 30 fps, 72,6 с, без цветокоррекции
- `montage3/build3.py` — сборка: `python3 montage3/build3.py VIDEO.mp4 VOICE.m4a WORKDIR out.mp4`
  (текст на экране, вырезки из озвучки и планы правятся в начале файла; `--audio-only` пересобирает только звук)
- `montage3/words_*.json` — тайминги слов
