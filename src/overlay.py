"""Video s překryvem: kurt, síť, 4 hráči, dráha míče a půdorys. Použití: overlay.py START END výstup [motion.npz players.pkl ball_motion.pkl události.json]"""
from zaber import nacti
import cv2, json, numpy as np, pickle, subprocess, sys
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tracking')); from players import G, V
a, b, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
D = sys.argv[4:] or ['out/motion.npz', 'out/players.pkl', 'out/ball_motion.pkl']; EV = json.load(open(D[3], encoding='utf-8')) if len(D) > 3 else dict(udalosti=[], vymeny=[])
z = np.load(D[0]); SC = float(z['scale']); u = lambda v: round(v * SC)      # rozměry v 1280x720
PL = pickle.load(open(D[1], 'rb')); BL = pickle.load(open(D[2], 'rb'))
NET = np.float64([V['sit']]) * SC
COL = {'A1': (255, 200, 0), 'A2': (80, 220, 80), 'B1': (80, 80, 255), 'B2': (255, 80, 220)}
p = subprocess.Popen([*f'ffmpeg -v error -y -f rawvideo -pix_fmt bgr24 -s {u(1280)}x{u(720)} -r 30000/1001 -i - -c:v libx264 -crf 20 -pix_fmt yuv420p -movflags +faststart'.split(), out], stdin=subprocess.PIPE)
Gi = np.diag([SC, SC, 1]) @ np.linalg.inv(G)
for f in range(a, b + 1):
    H = z['H'][f - int(z['start'])]; Hi = np.linalg.inv(H); im = nacti(f'data/frames/{f:05d}.jpg')
    w = lambda q: cv2.perspectiveTransform(cv2.perspectiveTransform(np.float64([q]), Gi), Hi)[0]
    pl = lambda q, c, cl: cv2.polylines(im, [np.round(q).astype(np.int32)], cl, c, u(2), cv2.LINE_AA)
    pl(w([[0, 0], [8, 0], [8, 16], [0, 16]]), (0, 255, 255), True); pl(w([[0, 8], [8, 8]]), (0, 160, 255), False)
    pl(cv2.perspectiveTransform(NET, Hi)[0], (255, 255, 0), True)
    mx, my, s, e = u(1130), u(20), u(15), u(15); cv2.rectangle(im, (mx-e, my-e), (mx+8*s+e, my+16*s+e), (40, 40, 40), -1)
    cv2.rectangle(im, (mx, my), (mx+8*s, my+16*s), (0, 255, 255), 1); cv2.line(im, (mx, my+8*s), (mx+8*s, my+8*s), (0, 160, 255), u(2))
    for k, (bx, g) in PL.get(f, {}).items():
        x, y, ww, hh = map(int, bx[:4]); cv2.rectangle(im, (x, y), (x+ww, y+hh), COL[k], u(2))
        cv2.putText(im, k, (x, y-u(5)), 0, .55*SC, COL[k], u(2), cv2.LINE_AA); cv2.circle(im, (int(mx+g[0]*s), int(my+(16-g[1])*s)), u(6), COL[k], -1)
    tr = [cv2.perspectiveTransform(cv2.perspectiveTransform(np.float64([[BL[u][:2]]]), z['H'][u - int(z['start'])]), Hi)[0, 0] if u in BL else None for u in range(max(a, f-20), f+1)]
    for q, r in zip(tr, tr[1:]):
        if q is not None and r is not None: cv2.line(im, tuple(map(int, q)), tuple(map(int, r)), (0, 0, 255), u(2), cv2.LINE_AA)
    if tr[-1] is not None: cv2.circle(im, tuple(map(int, tr[-1])), u(13), (0, 0, 255), u(2), cv2.LINE_AA)
    cv2.putText(im, f'{f}  mic: {"ano" if f in BL else "NENALEZEN"}', (u(15), u(700)), 0, .6*SC, (255, 255, 255), u(2), cv2.LINE_AA)
    rows = [(f"{e['snimek']} {'dopad' if e['kdo'] == 'zem' else e['kdo']} {e['jistota']:.0%}", COL.get(e['kdo'], (255, 255, 255))) for e in EV['udalosti'] if e['snimek'] <= f and e['kdo'] not in ('ztracen', 'nadhoz')][-6:]
    rows += [(f"VYMENA {r['zacatek']}-{r['konec']}: bod {r['bod'] or '?'} {r['jistota']:.0%}", (0, 255, 255)) for r in EV['vymeny'] if r['konec'] <= f][-1:]
    for n, (q, c) in enumerate(rows): cv2.putText(im, q, (u(15), u(40 + 24 * n)), 0, .7*SC, (0, 0, 0), u(5), cv2.LINE_AA); cv2.putText(im, q, (u(15), u(40 + 24 * n)), 0, .7*SC, c, u(2), cv2.LINE_AA)
    p.stdin.write(im.tobytes())
p.stdin.close(); p.wait()
