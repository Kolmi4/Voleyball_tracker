"""Nový zápas: kontrola rohů kurtu, uložení videa a jeho jméno. Výsledek je out/nove/<zápas>/rohy.json, z něj si zpracování vezme video, snímek a rohy."""
import math, os, re, shutil, unicodedata
PRIPONY = ('.mov', '.mp4', '.m4v')
REZERVA = 10 ** 9                                                          # tolik místa na disku zůstane volné

def zkontroluj_rohy(R):
    """Levý a pravý roh u kamery, pravý a levý vzadu, v bodech snímku vysokého 720 jako v zaber.py. Jiné pořadí nebo překřížený tvar je ValueError."""
    if not (isinstance(R, list) and len(R) == 4 and all(isinstance(p, list) and len(p) == 2 and all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in p) and p[1] <= 720 for p in R)): raise ValueError('rohy')
    for i in range(4):
        (a, b), (c, d), (e, f) = R[i], R[(i + 1) % 4], R[(i + 2) % 4]
        if (c - a) * (f - d) - (d - b) * (e - c) > -100: raise ValueError('pořadí rohů')
    if R[0][1] + R[1][1] <= R[2][1] + R[3][1]: raise ValueError('kamera je dole')
    return [[round(v, 1) for v in p] for p in R]

def slozka(video):
    """Jméno složky zápasu podle videa: IMG_8860.MOV je 8860, jako u dosavadních zápasů."""
    return re.sub(r'^IMG_(?=.)', '', os.path.splitext(video)[0])

def uloz_video(kam, nove, obsazene, jmeno, delka, proud):
    """Zkopíruje video z prohlížeče do složky kam a vrátí jeho cestu. Existující soubor nikdy nepřepíše a nevybere jméno, které už má jiné video nebo zápas. Nedokončená kopie nezůstane."""
    k, pripona = os.path.splitext(jmeno); k = re.sub(r'[^A-Za-z0-9_-]+', '_', unicodedata.normalize('NFKD', k).encode('ascii', 'ignore').decode()).strip('_')[:60] or 'video'
    if pripona.lower() not in PRIPONY: raise ValueError('přípona')
    os.makedirs(kam, exist_ok=True)
    if delka + REZERVA > shutil.disk_usage(kam).free: raise OSError('na disku není místo')
    for i in range(1, 1000):
        j = k + (f'-{i}' if i > 1 else '') + pripona; cil = kam + '/' + j
        if j in obsazene or os.path.exists(cil) or os.path.exists(os.path.join(nove, slozka(j))): continue
        try: f = open(cil + '.cast', 'xb')
        except FileExistsError: continue                                   # stejné jméno se zrovna kopíruje odjinud
        break
    try:
        with f:
            while delka > 0:
                if not (b := proud.read(min(delka, 1 << 20))): raise ConnectionError('video nedorazilo celé')
                f.write(b); delka -= len(b)
        os.rename(cil + '.cast', cil)
    except BaseException: os.remove(cil + '.cast'); raise
    return cil
