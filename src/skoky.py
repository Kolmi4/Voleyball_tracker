"""Skoky po míči: hráč leží nebo klečí natažený, takže je v obraze širší než vyšší. Hledá se v surových detekcích, sledování hráčů nízké rámečky zahazuje.
Doplní do událostí seznam 'skoky'; jestli šlo o skok ve výměně a zda byl úspěšný, určí statistiky.py.
Použití: skoky.py motion.npz yolox.pkl players.pkl udalosti.json (soubor událostí se doplní)"""
import cv2, json, numpy as np, os, pickle, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tracking')); from players import G; from zaber import zem
vzdal = lambda a, b: float(np.hypot(a[0] - b[0], .4 * (a[1] - b[1])))          # hloubka je méně přesná

def najdi(H, start, SC, det, PL):
    M = G @ np.diag([1/SC, 1/SC, 1]); L, out = [], []
    for i, h in enumerate(H):
        f = start + i
        for c, x, y, w, hh, s in det[f]:
            if c or s < .15 or w < hh: continue
            g = cv2.perspectiveTransform(np.float64([[[x + w/2, y + hh]]]), M @ h)[0, 0]
            if not (-1.5 < g[0] < 9.5 and -3 < g[1] < 19): continue
            r = min((r for r in L if 0 < f - r[-1][0] <= 8 and vzdal(r[-1][1], g) < 1.5), key=lambda r: vzdal(r[-1][1], g), default=None)
            r.append((f, g, w / hh)) if r else L.append([(f, g, w / hh)])
    for r in L:
        if len(r) < 4 or max(e[2] for e in r) < 1.2: continue
        f, g = r[0][:2]; k = min(((vzdal(PL[q][k][1], g), k) for q in range(f - 15, f + 1) for k in PL.get(q, {})), default=(9, None))      # kdo tam byl těsně předtím
        if k[0] < 1.5: out.append(dict(snimek=f, konec=r[-1][0], kdo=k[1]))
    return out

if __name__ == '__main__':
    z = np.load(sys.argv[1]); d = json.load(open(sys.argv[4], encoding='utf-8'))
    d['skoky'] = najdi(zem(z), int(z['start']), float(z['scale']), pickle.load(open(sys.argv[2], 'rb')), pickle.load(open(sys.argv[3], 'rb')))
    json.dump(d, open(sys.argv[4], 'w', encoding='utf-8'), ensure_ascii=False, indent=1); print('skoky', d['skoky'])
