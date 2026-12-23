"""Video s překryvem: kurt, síť, 4 hráči, dráha míče a půdorys. Použití: overlay.py START END výstup"""
import cv2, numpy as np, pickle, subprocess, sys
sys.path.insert(0, 'src/tracking'); from players import G
a, b, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
z = np.load('out/motion.npz'); PL = pickle.load(open('out/players.pkl', 'rb')); BL = pickle.load(open('out/ball_motion.pkl', 'rb'))
NET = np.float64([[[451.5, 300], [842, 295], [842, 341], [451, 345]]])
COL = {'A1': (255, 200, 0), 'A2': (80, 220, 80), 'B1': (80, 80, 255), 'B2': (255, 80, 220)}
p = subprocess.Popen(f'ffmpeg -v error -y -f rawvideo -pix_fmt bgr24 -s 1280x720 -r 30000/1001 -i - -c:v libx264 -crf 20 -pix_fmt yuv420p -movflags +faststart {out}'.split(), stdin=subprocess.PIPE)
Gi = np.linalg.inv(G)
for f in range(a, b + 1):
    H = z['H'][f - int(z['start'])]; Hi = np.linalg.inv(H); im = cv2.imread(f'data/frames/{f:05d}.jpg')
    w = lambda q: cv2.perspectiveTransform(cv2.perspectiveTransform(np.float64([q]), Gi), Hi)[0]
    pl = lambda q, c, cl: cv2.polylines(im, [np.round(q).astype(np.int32)], cl, c, 2, cv2.LINE_AA)
    pl(w([[0, 0], [8, 0], [8, 16], [0, 16]]), (0, 255, 255), True); pl(w([[0, 8], [8, 8]]), (0, 160, 255), False)
    pl(cv2.perspectiveTransform(NET, Hi)[0], (255, 255, 0), True)
    mx, my, s = 1130, 20, 15; cv2.rectangle(im, (mx-15, my-15), (mx+8*s+15, my+16*s+15), (40, 40, 40), -1)
    cv2.rectangle(im, (mx, my), (mx+8*s, my+16*s), (0, 255, 255), 1); cv2.line(im, (mx, my+8*s), (mx+8*s, my+8*s), (0, 160, 255), 2)
    for k, (bx, g) in PL.get(f, {}).items():
        x, y, ww, hh = map(int, bx[:4]); cv2.rectangle(im, (x, y), (x+ww, y+hh), COL[k], 2)
        cv2.putText(im, k, (x, y-5), 0, .55, COL[k], 2, cv2.LINE_AA); cv2.circle(im, (int(mx+g[0]*s), int(my+(16-g[1])*s)), 6, COL[k], -1)
    tr = [cv2.perspectiveTransform(cv2.perspectiveTransform(np.float64([[BL[u][:2]]]), z['H'][u - int(z['start'])]), Hi)[0, 0] if u in BL else None for u in range(max(a, f-20), f+1)]
    for q, r in zip(tr, tr[1:]):
        if q is not None and r is not None: cv2.line(im, tuple(map(int, q)), tuple(map(int, r)), (0, 0, 255), 2, cv2.LINE_AA)
    if tr[-1] is not None: cv2.circle(im, tuple(map(int, tr[-1])), 13, (0, 0, 255), 2, cv2.LINE_AA)
    cv2.putText(im, f'{f}  mic: {"ano" if f in BL else "NENALEZEN"}', (15, 700), 0, .6, (255, 255, 255), 2, cv2.LINE_AA)
    p.stdin.write(im.tobytes())
p.stdin.close(); p.wait()
