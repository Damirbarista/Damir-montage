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

## Монтаж 3 (Stories: казахский или русский?)
- `output/Damir_montage_3_Stories.mp4` — 1080x1920, 30 fps, 59,9 с; лицо ребёнка закрыто мишкой / блюром
- `montage3/edl.json` — оставленные куски речи, текст субтитров, зум, маска, скорость (правится здесь)
- `montage3/build3.py` — сборка: `python3 montage3/build3.py A.mov WORKDIR out.mp4`
  (в WORKDIR: `a1080.mkv` — прокси 1080x1920@30, и `faces0..3.json` от `montage3/faces.py` с моделью YuNet)

## Монтаж 4 (Stories, перезапись «казахский или русский?»)
- `output/Damir_montage_4_Stories.mp4` — 1080x1920, 30 fps, 55,6 с
- `montage4/edl.json` — куски речи и текст субтитров; сборка: `EDL=../montage4/edl.json python3 montage3/build3.py A.mov WORKDIR out.mp4`

## Монтаж 5 (аниме-ролик для Stories)
- `output/Damir_montage_5_Anime_Stories.mp4` — 1080x1920, 30 fps, 57,4 с, голос из озвучки без обработки
- `montage5/scenes.py`, `mouths.py` — описания сцен и положений рта (рисует FLUX.2-klein-4B через OpenVINO), `edl.json` — время слов, `build5.py` — движение, эффекты, субтитры
