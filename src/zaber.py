"""Hodnoty závislé na pohledu kamery, vše v 1280x720. Výběr proměnnou prostředí ZABER (výchozí IMG_8861), místo jména může být i cesta k rohy.json.
roh = rohy kurtu v referenčním snímku: bližší levý, bližší pravý, vzdálenější pravý, vzdálenější levý."""
import cv2, json, numpy as np, os
JADRA = min(4, os.cpu_count())      # víc ne, ať jde na počítači při výpočtu dělat něco jiného
ZABERY = {
    'IMG_8861': dict(roh=[[144, 626], [1175, 614], [748, 365], [520, 367]],                      # referenční snímek 460
                     sit=[[451.5, 300], [842, 295], [842, 341], [451, 345]],
                     hraci=(430, 300, 880, 560), vyrezy=[(410, 0), (410, 240)], strana=480, mic=(380, 0, 560, 580), znacky=(440, 60)),
    'IMG_8861_1500': dict(roh=[[94.7, 613.3], [1135.3, 604.7], [725.3, 381.7], [496.7, 379.3]],  # referenční snímek 1620, kamera se mezi výměnami pohnula
                          sit=[[420.8, 313], [811.3, 308], [811.3, 354], [420.3, 358]],
                          hraci=(430, 300, 880, 560), vyrezy=[(410, 0), (410, 240)], strana=480, mic=(380, 0, 560, 580), znacky=(440, 60)),
    'IMG_8862': dict(roh=[[152, 632.7], [1200, 634.7], [746, 404.7], [516, 404.7]],              # referenční snímek 1060
                     sit=[[438.7, 330], [824.7, 330], [829.3, 376], [440.7, 377.3]],
                     hraci=(370, 320, 830, 560), vyrezy=[(340, 0), (340, 180)], strana=540, mic=(340, 0, 560, 580), znacky=(390, 30)),
    'IMG_8860': dict(roh=[[88.7, 682], [1138.7, 652], [731.3, 436.7], [502.7, 440]],                    # referenční snímek 1600
                     sit=[[431.3, 366.7], [814, 362], [814, 406.7], [428, 412.7]],
                     hraci=(380, 370, 940, 640), vyrezy=[(340, 0), (340, 120)], strana=600, mic=(340, 0, 620, 580), znacky=(420, 120)),
}

def z_rohu(roh):
    """Ostatní hodnoty odvozené z rohů kurtu. Měřítko m je počet bodů na metr u vzdálenější čáry.
    Výřezy pro detektor: horní kvůli míči ve vzduchu a na vzdálenější půlce, spodní na bližší půlku a celý snímek (0) kvůli hráčům, kteří stojí na kraji.
    shortcut: násobky jsou ověřené na třech záběrech ze stejné vzdálenosti (28,5 bodu na metr), při jiném postavení kamery je zkontrolovat."""
    a, b, c, d = np.float64(roh); m = np.linalg.norm(c - d) / 8; x, _ = a + np.linalg.solve(np.stack([c - a, b - d], 1), b - a)[0] * (c - a)      # střed kurtu v obraze = průsečík úhlopříček
    vz, bl = (c[1] + d[1]) / 2, (a[1] + b[1]) / 2; pas = bl - .2 * (bl - vz); w = min(720, 21 * m)
    I = lambda *v: tuple(round(float(q)) for q in v)
    return dict(roh=roh, hraci=I(max(0, x - 8.7 * m), max(0, vz - 2.5 * m), x + 8.7 * m, pas), vyrezy=[I(x - w / 2, 0, w), I(x - w / 2, min(720, bl + .4 * (bl - vz)) - w, w), (0, 0, 0)], mic=I(x - w / 2, 0, w, pas))

_z = os.environ.get('ZABER', 'IMG_8861')
V = z_rohu(json.load(open(_z, encoding='utf-8'))['roh']) if _z.endswith('.json') else ZABERY[_z]

def zem(z):
    """Srovnání podle písku z motion.npz, starší soubory mají jen jedno společné."""
    return z['Hz'] if 'Hz' in z.files else z['H']

def nacti(cesta, *a):
    """Snímek z disku, z JPEG v paměti, nebo už rozbalený z ffmpeg (yuv420p). cv2.imread u chybějícího souboru vrací None, tady se řekne, který chybí."""
    if isinstance(cesta, np.ndarray): return cesta[:len(cesta) * 2 // 3] if a else cv2.cvtColor(cesta, cv2.COLOR_YUV2BGR_I420)      # jas je první dvě třetiny řádků
    pamet = isinstance(cesta, bytes); im = cv2.imdecode(np.frombuffer(cesta, np.uint8), *(a or (1,))) if pamet else cv2.imread(cesta, *a)
    if im is None: raise FileNotFoundError('poškozený snímek z videa' if pamet else f'nejde načíst snímek {cesta} (složka {os.getcwd()})')
    return im
