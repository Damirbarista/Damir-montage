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

## Субтитры 3 (горы)
- `output/Damir_subtitles_3_v2.mp4` — субтитры в пустых местах кадра (по `reference/ANALYSIS_3.md`); 2560x1440, 60 fps, 24 с, без монтажа и цветокоррекции
- `output/Damir_subtitles_3.mp4` — первая версия, субтитры снизу по центру
- `montage3/subs.json` — текст, тайминги и место каждой фразы (правится здесь)
- `montage3/build3.py` — сборка: `python3 montage3/build3.py SRC.mp4 out.mp4`
