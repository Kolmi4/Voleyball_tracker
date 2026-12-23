"""Přesnost míče proti ručním značkám. Zásah = střed do R px. Značky, R i chyby jsou v 1280x720."""
from zaber import nacti
import csv, sys, pickle, cv2, numpy as np
R = 10
L = list(csv.DictReader(open(sys.argv[1])))
if not L: raise SystemExit(f'{sys.argv[1]}: žádné značky')
SC = nacti(f"data/frames/{int(L[0]['frame']):05d}.jpg").shape[0] / 720
def yolo(p, th=.05):
    d = pickle.load(open(p, 'rb')); o = {}
    for f, b in d.items():
        b = [q for q in b if q[0] == 32 and q[5] >= th]
        if b: q = max(b, key=lambda q: q[5]); o[f] = (q[1] + q[3] / 2, q[2] + q[4] / 2)
    return o
def ev(D, name, L=L):
    D = {f: (q[0] / SC, q[1] / SC) for f, q in D.items()}
    for s in ('near', 'far', 'all'):
        l = [r for r in L if r['visible'] == '1' and s in (r['side'], 'all')]
        e = [np.hypot(D[int(r['frame'])][0] - float(r['x']), D[int(r['frame'])][1] - float(r['y'])) if int(r['frame']) in D else None for r in l]
        hit = sum(x is not None and x <= R for x in e); wrong = sum(x is not None and x > R for x in e)
        print(f'{name:18s} {s:5s} nalezen {hit:3d}/{len(l):3d} = {hit/len(l):5.1%}  spatne misto {wrong:2d}  bez detekce {e.count(None):2d}  med. chyba {np.median([x for x in e if x is not None and x<=R] or [np.nan]):.1f} px')
    print('   mimo:', [int(r['frame']) for r in L if r['visible']=='1' and not (int(r['frame']) in D and np.hypot(D[int(r['frame'])][0]-float(r['x']), D[int(r['frame'])][1]-float(r['y']))<=R)], '| hlášen při zakrytí:', [int(r['frame']) for r in L if r['visible']=='0' and int(r['frame']) in D])
if __name__ == '__main__':
    import os
    if os.path.exists(sys.argv[2]): ev(yolo(sys.argv[2]), 'YOLOX-m'); 
    ev(pickle.load(open(sys.argv[3], 'rb')), 'pohyb+drahy')
