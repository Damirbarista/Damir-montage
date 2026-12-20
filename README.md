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

## Монтаж 3 (сторис «медленное утро» — оладьи и чай)
- `output/Damir_montage_3_story.mp4` — 1080x1920, 30 fps, 10,5 с, сторис без надписей
- `montage3/edl3.json` — куски исходника, скорость (слоумо из 60 fps), наезды (правится здесь)
- `montage3/build3.py` — сборка: `python3 montage3/build3.py SOURCE.mp4 WORKDIR out.mp4`
  (нужны: ffmpeg, numpy, scipy, pillow)
