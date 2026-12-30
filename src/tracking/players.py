"""Sledování 4 hráčů: poloha nohou v metrech na kurtu, 2 stopy na každé půlce, přiřazení podle předpovědi polohy.
Kurt: x 0-8 m, y 0 (bližší koncová čára) - 16 m, síť y=8."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); from zaber import V, zem
import cv2, numpy as np, pickle
from itertools import permutations
REFC = np.float32(V['roh'])
G = cv2.getPerspectiveTransform(REFC, np.float32([[0, 0], [8, 0], [8, 16], [0, 16]]))

def na_kurtu(det, P, SC):
    """Osoby, které stojí na kurtu nebo těsně kolem: [(poloha v metrech, rámeček)]. P převádí snímek na metry."""
    L = []
    for c, x, y, w, hh, s in det:
        if c or s < .15 or hh < 35 * SC: continue
        g = cv2.perspectiveTransform(np.float64([[[x + w/2, y + hh]]]), P)[0, 0]
        if -1.5 < g[0] < 9.5 and -3 < g[1] < 19: L.append((g, (x, y, w, hh, s)))
    return L

def bez_casti(l):
    """Vyřadí rámečky, které leží skoro celé ve větším rámečku ze stejné půlky: je to kus téhož hráče, ne jeho spoluhráč."""
    pr = lambda a, b: max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])) * max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    pl = lambda a: a[2] * a[3]
    return [d for d in l if not any(pl(o[1]) > pl(d[1]) and pr(d[1], o[1]) > .8 * pl(d[1]) for o in l)]

def dopln_osoby(D, X, H, k, od, do):
    """Osoby se hledají jen na každém k-tém snímku, ostatní snímky od-do (bez do) je dostanou z nejbližšího takového, posunuté podle pohybu kamery. X = vzhled osob podle rámečku."""
    for f in range(od, do):
        g = min(k * round(f / k), k * ((len(H) - 1) // k))
        if f == g: continue
        M = np.linalg.inv(H[f]) @ H[g]; D[f], X[f] = [], {}
        for c, x, y, w, h, s in D[g]:
            u, v = cv2.perspectiveTransform(np.float64([[[x + w/2, y + h]]]), M)[0, 0]; b = (u - w/2, v - h, w, h, s); D[f].append((c, *b))
            if (x, y, w, h, s) in X[g]: X[f][b] = X[g][x, y, w, h, s]

def run(motion='out/motion.npz', yolox='out/yolox.pkl', out='out/players.pkl', M=G):
    z = np.load(motion); R = sleduj(zem(z), pickle.load(open(yolox, 'rb')), int(z['start']), float(z['scale']), {}, M); pickle.dump(R, open(out, 'wb')); return R

def sleduj(H, det, a, SC, stav, M=G):
    """Sledování od snímku a (H začíná jím). Ve stav zůstane, kde kdo je, takže příští volání se stejným stav pokračuje na dalších snímcích."""
    M = M @ np.diag([1/SC, 1/SC, 1]); R = {}; tr, vel, seen, ht = (stav.setdefault(k, {}) for k in ('tr', 'vel', 'seen', 'ht'))
    for i, h in enumerate(H, a):
        P = M @ h; L = na_kurtu(det[i], P, SC)
        R[i] = {}
        # jistý hráč uvnitř kurtu se nezahazuje, i když je daleko od obou stop; kdo to je, rozhodne identita.py
        jasny = lambda d: d[1][4] > .6 and -.5 < d[0][0] < 8.5 and (d[0][1] < 7.5 or d[0][1] > 9.5)
        mimo = lambda d: not -.5 < d[0][0] < 8.5                                         # za postranní čárou: buď hráč, který tam doběhl, nebo divák
        for ids, sel in (('A1 A2'.split(), lambda g: g[1] < 8.7), ('B1 B2'.split(), lambda g: g[1] >= 8.7)):
            l = bez_casti(sorted([d for d in L if sel(d[0])], key=lambda d: -d[1][4]))[:4]
            if ids[0] not in tr:
                if len(l) < 2: continue
                for k, d in zip(ids, sorted(sorted(l, key=mimo)[:2], key=lambda d: d[0][0])): tr[k] = d[0]; vel[k] = np.zeros(2); seen[k] = i
            best = None
            for m in permutations(list(range(len(l))) + [-1, -1], 2):
                c = 0
                for k, j in zip(ids, m):
                    if j < 0: c += 2.5 + .1 * (i - seen[k]); continue
                    dd = (l[j][0] - tr[k] - vel[k] * (i - seen[k] if i - seen[k] < 5 else 0)) * (1, .25)   # hloubka je méně přesná
                    e = np.hypot(*dd); near = e < 2.0 + (0 if mimo(l[j]) else .1 * (i - seen[k])); c += e - .3 * l[j][1][4] if near else 99 if mimo(l[j]) else 2.4 if jasny(l[j]) else 9      # schovaný hráč se neobjeví daleko mimo kurt, to je divák
                if best is None or c < best[0]: best = (c, m)
            for k, j in zip(ids, best[1]):
                if j < 0: continue
                g, b = l[j]; n = i - seen[k]; x, y, w, hh, _ = b
                # nohy zakryté bližším hráčem: rámeček je krátký, spodek dopočítat z obvyklé výšky
                occ = any(o is not l[j] and o[1][1] + o[1][3] > y + hh + 5 * SC and o[1][0] < x + w and o[1][0] + o[1][2] > x and o[1][1] < y + hh for o in L)
                if occ and k in ht and hh < .9 * ht[k]:
                    g = cv2.perspectiveTransform(np.float64([[[x + w/2, y + ht[k]]]]), P)[0, 0]
                elif not occ: ht[k] = .95 * ht.get(k, hh) + .05 * hh
                if n and np.hypot(*((g - tr[k]) * (1, .25))) > 2.0 + .1 * n: tr[k] = g; vel[k] = np.zeros(2); n = 0
                if n: vel[k] = .8 * vel[k] + .2 * np.clip((g - tr[k]) / n, -.3, .3)
                tr[k] = .5 * tr[k] + .5 * g; seen[k] = i; R[i][k] = (b, tuple(tr[k]))
    return R

if __name__ == '__main__':
    R = run(*sys.argv[1:4]); n = len(R)
    for k in ('A1', 'A2', 'B1', 'B2'):
        f = [q for q in R if k in R[q]]; p = np.array([R[q][k][1] for q in f])
        gap = max(np.diff([min(R) - 1] + f + [max(R) + 1])) - 1
        print(k, f'{len(f)/n:.1%} snímků, nejdelší výpadek {gap}, x {p[:,0].min():.1f}-{p[:,0].max():.1f} m, y {p[:,1].min():.1f}-{p[:,1].max():.1f} m, max krok {np.linalg.norm(np.diff(p,axis=0),axis=1).max():.2f} m')
