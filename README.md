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

## Монтаж 3 (два года поражений → победы 2026)
- `output/Damir_montage_3_clean_voice.mp4` — 1920x1080, 30 fps, 101 с, очищенный громкий голос + эффекты, без музыки; `.srt` — субтитры
- `montage3/edl.json` — нарезка речи, русские субтитры, врезки с чемпионатов (правится здесь)
- `montage3/build3.py` — сборка; музыка переключается на «победил» (41,4 с):
  `python3 montage3/build3.py IMG_6292.mov IMG_6293.mov BROLL.mp4 WORKDIR out.mp4 --music1 грустный.mp3 --music2 победный.mp3`
  (нужны ffmpeg, numpy, pillow, opencv-python-headless, pyrnnoise; `--offset1/--offset2` — с какой секунды брать трек)
- Цветокоррекции нет; шрифты Montserrat и Caveat (OFL)
