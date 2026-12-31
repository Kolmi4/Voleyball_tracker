"""Stránka zápasu: hotové statistiky a dráhy hráčů vloží do zapas.html. Nic nepočítá znovu, jen kreslí to, co spočítal statistiky.py.
Použití: zapas.py statistiky.json players.pkl výstup.html [--nazev "Zápas 23. 12. 2026"]"""
import argparse, base64, cv2, functools, json, numpy as np, os, pickle, sys
TADY = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(TADY))
from statistiky import FPS, ID, misto, platne, polohy, rozbor
from pohyb import pohyb
KROK = .6      # rozestup stop v metrech, jen pro kresbu

def na_hriste(k, xy):
    """Z pohledu vlastní půlky (tak je vrací polohy) na celé hřiště shora, otočené jako na videu: A blíž ke kameře dole, B nahoře, síť y = 8."""
    return np.stack([xy[:, 0], 8 + xy[:, 1]] if k[0] == 'A' else [8 - xy[:, 0], 8 - xy[:, 1]], 1)

def stopy(k, q):
    """Šlépěje po dráze: [x, y, směr ve stupních, čas 0-1]. Chvění na místě stopy nepřidává, protože se měří vzdálenost od poslední."""
    if not len(q): return []
    body = [0]
    for i in range(1, len(q)):
        if np.linalg.norm(q[i] - q[body[-1]]) >= KROK: body.append(i)
    out = []
    for n, i in enumerate(body[1:], 1):
        d = q[i] - q[body[n-1]]; v = np.linalg.norm(d)
        if v > 1.2: continue                                               # přeskok v dráze, ne krok
        s = .15 * (-1) ** n; out.append([*(q[i] + s * np.array([-d[1], d[0]]) / v), np.degrees(np.arctan2(d[0], -d[1])), i / len(q)])
    if not out: m = np.median(q, 0); out = [[m[0] - .15, m[1], 180 * (k[0] == 'B'), 0], [m[0] + .15, m[1], 180 * (k[0] == 'B'), 0]]      # stál na místě, čelem k síti
    return [[round(float(x), 2) for x in o] for o in out]

def mic(PL, r):
    """Místa doteků [x, y, hráč] a dopad. Když hráč při doteku není vidět, dotek se nekreslí."""
    out = []
    for d in platne(r)[0]:
        m = misto(PL, d['kdo'], d['snimek'])
        if m is None:
            p = [PL[f][d['kdo']][1] for f in range(d['snimek'] - 15, d['snimek'] + 16) if d['kdo'] in PL.get(f, {})]
            m = np.median(p, 0) if p else None
        out.append(None if m is None else [round(float(m[0]), 2), round(float(16 - m[1]), 2), d['kdo']])
    g = r['dopad']; return out, g and [g[0], round(16 - g[1], 2)]

def hodnoceni(r):
    """Ke každému doteku [co to bylo, jak dopadl]. Zkažený je právě ten, který statistiky počítají jako chybu, a tou vždycky výměna končí.
    U ručně opraveného bodu se neví, jak poslední dotek dopadl, je tam None.
    Neubráněný: hráč na míč po útoku soupeře sáhl, ale bod padl. Podle zadání to chyba není."""
    D, N, _ = platne(r); A, zdroj, _ = rozbor(r); z = bool(r['podani']); out = []; konci = [c for k, c in A if D and k == D[-1]['kdo']]
    for i, d in enumerate(D):
        posl = i == len(D) - 1; pres = konci.count('utok') and D[-1]['kdo'][0] == r['bod'] or 'utok_chyby' in konci if posl else D[i+1]['kdo'][0] != d['kdo'][0]
        typ = 'podání' if z and not i else 'útok' if pres else 'příjem' if z and i == 1 else 'nahrávka' if N[i] == 2 else 'obrana' if N[i] == 1 else 'třetí dotek'
        out.append([typ, 'ok' if not posl else 'zkazeny' if any(c.endswith('_chyby') for c in konci) else 'neubraneny' if zdroj == 'utok' and r['bod'] != d['kdo'][0] else 'ok'])
    if out and r.get('rucne'): out[-1][1] = None
    return out

def primo(dopad, h):
    """Dopad přímo z útoku, nikdo už se míče nedotkl. h = hodnoceni výměny."""
    return bool(dopad and h and h[-1][0] == 'útok')

def teplo(xy):
    """Průhledné PNG přes celý výřez s kurtem: čím sytější, tím déle tam hráč stál. Barvu mu dá stránka. K tomu místo, kde stál nejvíc."""
    H = np.histogram2d(xy[:, 1], xy[:, 0], bins=(88, 48), range=((-3, 19), (-2, 10)))[0].astype(np.float32); H = cv2.GaussianBlur(H, (0, 0), 2)
    r, c = np.unravel_index(H.argmax(), H.shape); a = np.clip(cv2.resize(H, (480, 880), interpolation=cv2.INTER_CUBIC) / (H.max() + 1e-9), 0, 1) ** .7
    im = np.zeros((880, 480, 4), np.uint8); im[..., 3] = 255 * a
    return 'data:image/png;base64,' + base64.b64encode(cv2.imencode('.png', im)[1]).decode(), [round((c + .5) / 4 - 2, 2), round((r + .5) / 4 - 3, 2)]

@functools.lru_cache
def pisky(M=80):
    """Tři textury písku, světlo zleva shora, pokaždé stejné. Šedá 128 = barva písku ze stránky, světlejší a tmavší jsou hrbolky.
    out: neupravený okolo kurtu; hriste: uhrabané tahy a přes ně vlnky, 8 x 16 m a 0,3 m přesah; rozslap: důlky od nohou, stránka je ukáže jen tam, kde se ve výměně běhalo."""
    W, H = 12 * M, 22 * M; rng = np.random.default_rng(7); Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
    def sum_(sx, sy=None): a = cv2.GaussianBlur(rng.standard_normal((H, W)).astype(np.float32), (0, 0), sigmaX=sx, sigmaY=sy or sx, borderType=cv2.BORDER_REFLECT); return a / a.std()
    def svetlo(v): gy, gx = np.gradient(v); return gy + .7 * gx
    def hrbolky(*s): a = svetlo(sum_(*s)); return a / a.std()
    def dulky(druhy):
        v = np.zeros((H, W), np.float32)
        for s, hustota, vaha in druhy:
            b = (rng.random((H, W)) < hustota / M ** 2).astype(np.float32) * (.5 + rng.random((H, W)).astype(np.float32))
            v -= vaha * s ** 2 * (cv2.GaussianBlur(b, (0, 0), sigmaX=s * 1.15, sigmaY=s) - .62 * cv2.GaussianBlur(b, (0, 0), sigmaX=s * 1.7, sigmaY=s * 1.5))
        L = svetlo(v); return np.tanh(L / np.percentile(np.abs(L), 80) * .75)
    def obraz(L): return 'data:image/webp;base64,' + base64.b64encode(cv2.imencode('.webp', cv2.cvtColor(np.clip(127.5 * (1 + .9 * L), 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR), [cv2.IMWRITE_WEBP_QUALITY, 60])[1]).decode()
    zrno, vlneni = sum_(1.15), hrbolky(34, 26); u = X % (1.05 * M)
    tahy = .03 * np.cos((u + .8 * sum_(6, 90)) * 2 * np.pi / 14) * (.75 + .25 * np.tanh(sum_(5, 40))) + .045 * (np.exp(-((u - 3) / 2.2) ** 2) - np.exp(-((u - 8) / 2.4) ** 2))
    f = 2 * np.pi * Y / 46 + 1.5 * sum_(120, 60) + .45 * sum_(34, 22); vlnky = .042 * (np.sin(f) + .35 * np.sin(2 * f + .8)) * (.6 + .4 * np.tanh(sum_(130, 80)))
    zbytky = np.clip(sum_(70, 110) - .2, 0, 1)                             # v outu jsou tahy hrábí jen místy
    out = .05 * zrno + .026 * vlneni + .03 * hrbolky(16, 12) + .06 * dulky(((14, 9, 1), (22, 4, 1.6))) + .7 * tahy * zbytky - .03
    a, b, c, d = (int(v * M) for v in (2.7, 19.3, 1.7, 10.3))
    return dict(out=obraz(out), hriste=obraz((.045 * zrno + .02 * vlneni + tahy + vlnky)[a:b, c:d]), rozslap=obraz(.03 * zrno + .34 * dulky(((8, 26, 1), (12, 13, 1.7), (5, 30, .45))) - .035))

def slapano(p, m=10):
    """Kudy se ve výměně běhalo, 0-1 přes celý výřez, 10 cm na bod."""
    a = np.zeros((22 * m, 12 * m), np.uint8)
    for q in p.values():
        b = np.round((q + (2, 3)) * m * 16).astype(int)
        for u, v, d in zip(b, b[1:], np.linalg.norm(np.diff(q, axis=0), axis=1)):
            if d < 1: cv2.line(a, tuple(map(int, u)), tuple(map(int, v)), 255, 8, cv2.LINE_AA, 4)
    return np.clip(cv2.GaussianBlur(a, (0, 0), 1.2) / 255 * 1.1, 0, 1)

def cely_zapas(M):
    """Každá výměna kurt trochu víc rozšlape."""
    return 1 - np.prod([1 - .8 * m for m in M], 0)

def maska(a):
    """Průhledné PNG pro CSS masku."""
    im = np.zeros((*a.shape, 4), np.uint8); im[..., 3] = 255 * a
    return 'data:image/png;base64,' + base64.b64encode(cv2.imencode('.png', im)[1]).decode()

def data(s, PL, nazev):
    pol = {k: na_hriste(k, p['xy']) for k, p in polohy(PL, s['vymeny']).items()}; V, M = [], []
    for r in s['vymeny']:
        p = {k: na_hriste(k, o['xy']) for k, o in polohy(PL, [r]).items()}; (doteky, dopad), h = mic(PL, r), hodnoceni(r); M.append(slapano(p))
        V.append({c: r[c] for c in ('podani', 'delka', 'prelety', 'vitez', 'skore', 'zdroj', 'autor', 'chyba', 'rychlost', 'jistota', 'duvod')} | dict(
            snimek=r.get('snimek', r['zacatek']), rucne=r.get('rucne'), pridany='po' in r, puvodni=(q := r.get('puvodni')) and {c: q[c] for c in ('vitez', 'zdroj', 'autor', 'chyba', 'rychlost')} | dict(hodnoceni=hodnoceni(q)),
            cas=r['zacatek'] / FPS, doteky=doteky, hodnoceni=h, primo=primo(dopad, h), kdo=[d['kdo'] for d in platne(r)[0]], dopad=dopad, stopy={k: stopy(k, q) for k, q in p.items()}, slapano=maska(M[-1]), pohyb=pohyb(PL, r)))
    t = {k: teplo(q) for k, q in pol.items() if len(q)}
    return {c: s[c] for c in ('skore', 'sety', 'jmena', 'tymy', 'hraci', 'metry', 'rychlost')} | dict(
        nazev=nazev, pisky=pisky(), slapano=maska(cely_zapas(M)), vymeny=V, teplo={k: v[0] for k, v in t.items()}, vrchol={k: v[1] for k, v in t.items()}, stred={k: np.round(np.median(q, 0), 1).tolist() if len(q) else None for k, q in pol.items()})

def vloz(sablona, d):
    """Stránka ze šablony; vzhled, společné funkce i data jsou uvnitř. Data se vkládají poslední, aby se v nich už nic nenahrazovalo."""
    cti = lambda n: open(os.path.join(TADY, n), encoding='utf-8').read()
    return cti(sablona).replace('/*STYL*/', cti('zapas.css')).replace('/*SPOLECNE*/', cti('spolecne.js')).replace('/*PREHRANI*/null', cti('prehrani.js')).replace('/*DATA*/null', json.dumps(d, ensure_ascii=False).replace('<', '\\u003c'))

if __name__ == '__main__':
    a = argparse.ArgumentParser(); [a.add_argument(n) for n in ('statistiky', 'players', 'vystup')]; a.add_argument('--nazev', default='Zápas'); a = a.parse_args()
    h = vloz('zapas.html', data(json.load(open(a.statistiky, encoding='utf-8')), pickle.load(open(a.players, 'rb')), a.nazev))
    open(a.vystup, 'w', encoding='utf-8').write(h); print(a.vystup, len(h) // 1024, 'kB')
