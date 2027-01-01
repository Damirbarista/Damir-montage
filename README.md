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

## Монтаж 3 (Пуровер, «первый кофе 2027»)
- `output/Damir_montage_3_PourOver.mp4` — 1080x1920, 30 fps, 27 с; `..._clean.mp4` — без надписей
- `montage3/build3.py` — склейки (EDL), тексты, звук; `montage3/grade.py` — цветокоррекция
- сборка: `python3 montage3/build3.py ПАПКА_С_КЛИПАМИ WORKDIR out.mp4` (в конце `99` — пересобрать только тексты и звук)
  (нужны: ffmpeg, numpy, opencv-python-headless, pillow; шрифт — Playfair Display, OFL; музыка — ElevenLabs Music)
