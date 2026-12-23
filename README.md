# Voleyball_tracker

Automatické skóre a statistiky z videa beachvolejbalu. Stav: fáze 0 (ověření).

## Fáze 0: ověření na IMG_8861 (snímky 240-689, 15 s)
Kontext, stav a další kroky jsou v `HANDOFF.md`.

Závislosti: FFmpeg v PATH a `pip install opencv-python-headless numpy` plus jeden z balíčků:
`onnxruntime-directml` (Windows, GPU přes DirectML, stačí běžný ovladač), `onnxruntime-gpu` (NVIDIA CUDA) nebo `onnxruntime` (jen CPU).
Detektor si GPU vybere sám a vypíše, na čem běží. Váhy: `weights/yolox_m.onnx` (YOLOX release 0.1.1rc0, Apache-2.0).
Složky `data/raw`, `data/frames`, `weights` a `out` je potřeba předem vytvořit.

    ffmpeg -i data/raw/IMG_8861.mp4 -fps_mode passthrough -start_number 0 -qscale:v 2 data/frames/%05d.jpg
    python src/calibration/motion.py 240 689 out/motion.npz 460     # poslední číslo = referenční snímek úseku
    python src/tracking/yolox.py 240 689 out/yolox.pkl
    python src/tracking/ball_motion.py out/motion.npz out/ball_motion.pkl out/yolox.pkl
    python src/tracking/players.py
    python src/evaluate.py data/labels/ball_8861_240-689.csv out/yolox.pkl out/ball_motion.pkl
    python src/overlay.py 240 689 out/prekryv.mp4

Rohy kurtu v `players.py` (REFC) platí jen pro referenční snímek 460. Jiný úsek potřebuje vlastní referenci i rohy.
Značky míče: `data/labels/*.csv`, čísla snímků od 0, 1280x720. Půlka = odhad podle velikosti míče.

### Výsledky (zásah = střed míče do 10 px od ruční značky)
| Úsek | YOLOX-m | Více snímků + YOLOX |
|---|---|---|
| Hlavní, bližší půlka | 35/70 | 64/70 |
| Hlavní, vzdálenější půlka | 21/78 | 65/78 |
| Kontrolní výměna (snímky 1500-1739, neladěno) | 7/40 | 34/40 |

Míč chybí hlavně při dotecích a před tmavým pruhem za sítí. Kalibrace platí jen v rámci jedné výměny.
Videa, snímky a váhy modelů do gitu nepatří.
