"""Data pro přehrání výměny na kurtu: kudy hráči běhali, kdy se kdo dotkl míče a kdo vyskočil. Jen pro kresbu, statistiky z toho nic nepočítají."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as okna
from statistiky import FPS, ID, platne
KROK = 3      # každý třetí snímek, tedy deset poloh za vteřinu
OKRAJ = 30, 66      # o kolik snímků před podáním a po konci výměny se dráha počítá, video začíná vteřinu před a končí dvě po
G = np.exp(-.5 * (np.arange(-15, 16) / 6) ** 2); G /= G.sum()
median = lambda v, n: np.median(okna(np.pad(v, n // 2, 'edge'), n), -1)

def videt(PL, k, a, b):
    """(snímky a-b, kdy je hráč vidět; rámečky [y, výška]; místa na kurtu)"""
    f = [q for q in range(a, b) if k in PL.get(q, {})]
    return np.array(f), np.array([PL[q][k][0][1:4:2] for q in f]), np.array([PL[q][k][1] for q in f])

def zdvihy(PL, k, a, b, prah=.15, w=14):
    """[(snímek, výška v m)]: kdy se nohy i hlava zvednou zároveň a zase vrátí. Samotné nohy zakryje spoluhráč a samotný vršek zvednou ruce."""
    f, B, _ = videt(PL, k, a - 75, b + 75)
    if len(f) < 30: return []
    t = np.arange(a - 30, b + 31); vrch, dno, vyska = (np.interp(t, f, v) for v in (B[:, 0], B[:, 0] + B[:, 1], B[:, 1])); metr = median(vyska, 61) / 1.75; h = np.full(len(t), np.inf)      # metr podle běžné výšky postavy v obraze
    for v in (dno, vrch):
        v = median(v, 3); o = okna(np.pad(v, w, 'edge'), 2 * w + 1); h = np.minimum(h, np.minimum(np.percentile(o[:, :w-4], 80, 1), np.percentile(o[:, -w+4:], 80, 1)) - v)      # stál tam před odrazem i po dopadu
    h /= metr; out = []; i = w
    while i < len(h) - w:
        if h[i] > prah:
            j = i
            while j < len(h) and h[j] > prah / 2: j += 1
            v = float(h[i:j].max()); s = int(round(t[i] + np.flatnonzero(h[i:j] > v / 2).mean()))
            if out and s - out[-1][0] <= 12: out[-1] = max(out[-1], (s, v), key=lambda q: q[1])      # jeden výskok rozdělený zakrytím
            else: out.append((s, v))
            i = j
        i += 1
    return out

def vyskoky(PL, r):
    """[(hráč, snímek, výška)]: výskok u doteku nad hlavou, nebo blok u sítě, když hraje soupeř. Ostatní zdvihy bývají jen zakryté nohy."""
    out, D = [], platne(r)[0]
    for k in ID:
        for f, h in zdvihy(PL, k, r['zacatek'], r['konec']):
            p = videt(PL, k, f - 20, f + 21)[2]; usit = len(p) and abs(np.median(p[:, 1]) - 8) < 3
            if any(abs(d['snimek'] - f) <= 12 and (d['kdo'] == k and d['horem'] or d['kdo'][0] != k[0] and usit) for d in D): out.append((k, f, h))
    return out

def draha(PL, k, a, b, V):
    """Vyhlazené polohy na celém hřišti v centimetrech, [x, y, x, y, ...]. Ve výskoku se nohy promítnou o metry jinam, tam se poloha dopočítá."""
    f, _, p = videt(PL, k, a - 20, b + 20)
    ok = np.array([all(o != k or abs(q - s) > 10 for o, s, _ in V) for q in f], bool)
    if ok.sum() < 15: return None
    t = np.arange(a, b + 1); x, y = (np.convolve(np.pad(median(np.interp(t, f[ok], v), 25), 15, 'edge'), G, 'valid')[::KROK] for v in p[ok].T)
    return np.round(100 * np.stack([x, 16 - y], 1)).astype(int).ravel().tolist()

def pohyb(PL, r):
    """Časy jsou ve vteřinách od podání. Bod přidaný ručně nemá co přehrát."""
    D = platne(r)[0]
    if not D: return None
    V = vyskoky(PL, r); cas = lambda f: round((f - r['zacatek']) / FPS, 3); od = r['zacatek'] - OKRAJ[0]
    return dict(od=cas(od), hz=FPS / KROK, casy=[cas(d['snimek']) for d in D], horem=[d['horem'] is not False for d in D], vyskoky=[dict(k=k, t=cas(f), h=round(h, 2)) for k, f, h in V], drahy={k: draha(PL, k, od, r['konec'] + OKRAJ[1], V) for k in ID})
