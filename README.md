# Voleyball_tracker

Automatické skóre a statistiky z videa beachvolejbalu. Stav: fáze 0 (ověření).

## Fáze 0: ověření na IMG_8861 (snímky 240-689, 15 s)
Kontext, stav a další kroky jsou v `HANDOFF.md`.

Závislosti: FFmpeg v PATH a `pip install opencv-python-headless numpy` plus jeden z balíčků:
`onnxruntime-directml` (Windows, GPU přes DirectML, stačí běžný ovladač), `onnxruntime-gpu` (NVIDIA CUDA) nebo `onnxruntime` (jen CPU).
Detektor si GPU vybere sám a vypíše, na čem běží. Váhy: `weights/yolox_m.onnx` (YOLOX release 0.1.1rc0, Apache-2.0).
Složky `data/raw`, `data/frames`, `weights` a `out` je potřeba předem vytvořit.

    ffmpeg -i data/raw/IMG_8861.MOV -fps_mode passthrough -start_number 0 -qscale:v 2 data/frames/%05d.jpg
    python src/calibration/motion.py 240 689 out/motion.npz 460     # poslední číslo = referenční snímek úseku
    python src/tracking/yolox.py 240 689 out/yolox.pkl
    python src/tracking/ball_motion.py out/motion.npz out/ball_motion.pkl out/yolox.pkl
    python src/tracking/players.py
    python src/evaluate.py data/labels/ball_8861_240-689.csv out/yolox.pkl out/ball_motion.pkl
    python src/overlay.py 240 689 out/prekryv.mp4

Rohy kurtu v `zaber.py` platí jen pro referenční snímek 460. Jiný úsek potřebuje vlastní referenci i rohy.
Kontrolní výměna: `motion.py 1500 1739 out/motion_1500.npz 1620`, dál stejně s vlastními názvy výstupů.
Rozměry v kódu i značky míče (`data/labels/*.csv`, čísla snímků od 0) jsou v jednotkách 1280x720, skripty je přepočítají podle výšky snímku. Půlka = odhad podle velikosti míče.

### Výsledky na 1080p (Windows, GTX 1660; zásah = střed míče do 10 px v 1280x720)
| Úsek | YOLOX-m | Více snímků + YOLOX | totéž na 720p zmenšených z 1080p |
|---|---|---|---|
| Hlavní, bližší půlka | 37/70 | 65/70 | 64/70 |
| Hlavní, vzdálenější půlka | 33/78 | 71/78 | 68/78 |
| Kontrolní výměna (snímky 1500-1739, neladěno) | 18/40 | 38/40 | 38/40 |

### IMG_8862, pohled z druhé strany (1080p, snímky 730-1355, celá výměna, neladěno)
| Půlka | YOLOX-m | Více snímků + YOLOX |
|---|---|---|
| Bližší | 46/47 | 46/47 |
| Vzdálenější | 47/56 | 52/56 |

Rámeček hráče: bližší 100 a 100 %, vzdálenější 92 a 91 % snímků. Označení A = bližší půlka záběru, tedy opačný tým než u IMG_8861.
Rohy, síť a výřezy pro každý pohled jsou v `src/zaber.py`, přepíná je proměnná prostředí `ZABER=IMG_8862`. Referenční snímek je 1060.
Skripty se pouštějí ze složky `out/8862`, která má vlastní `data/frames`, `weights` a `out`, např. `python ../../src/tracking/yolox.py 730 1355 out/yolox.pkl`.

### Původní výsledky na 720p z cloudu
| Úsek | YOLOX-m | Více snímků + YOLOX |
|---|---|---|
| Hlavní, bližší půlka | 35/70 | 64/70 |
| Hlavní, vzdálenější půlka | 21/78 | 65/78 |
| Kontrolní výměna (snímky 1500-1739, neladěno) | 7/40 | 34/40 |

Míč chybí hlavně při dotecích a před tmavým pruhem za sítí. Kalibrace platí jen v rámci jedné výměny.
Videa, snímky a váhy modelů do gitu nepatří.
