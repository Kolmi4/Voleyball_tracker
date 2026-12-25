"""Pohyb kamery: homografie každého snímku na referenční snímek (SIFT + RANSAC).
Každý snímek se registruje přímo na referenci, takže se nehromadí drift."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); from zaber import JADRA, V, nacti
import numpy as np, cv2
from multiprocessing import Pool
FR, REF = 'data/frames/%05d.jpg', int(sys.argv[4]) if len(sys.argv) > 4 else 460
A, B, OUT = (int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]) if len(sys.argv) > 3 else (240, 689, 'out/motion.npz')

def feats(snimek):
    g = nacti(snimek, 0); k0 = min(1, 720 / g.shape[0]); s = g.shape[0] * k0 / 720; u = lambda v: round(v * s)      # rozměry níže jsou v 1280x720
    if k0 < 1: g = cv2.resize(g, None, fx=k0, fy=k0, interpolation=cv2.INTER_AREA)      # 720p stačí, čára sedí stejně jako z 1080p
    m = np.full(g.shape, 255, np.uint8)
    x0, y0, x1, y1 = V['hraci']; m[u(y0):u(y1), u(x0):u(x1)] = 0              # oblast hráčů
    m[:, :u(60)] = 0; m[:u(180), :u(120)] = 0     # okraj / prst
    # polovina bodů z haly, polovina z písku, aby registrace nepreferovala jen strop
    out = []
    for y0, y1 in ((0, 380), (380, 720)):
        o = max(0, u(y0) - 32); mm = m[o:u(y1) + 32].copy(); mm[:u(y0) - o] = 0; mm[u(y1) - o:] = 0      # výřez, ne jen maska: SIFT vybírá nejsilnější body ještě před maskou
        k, d = cv2.SIFT_create(1000, contrastThreshold=.01).detectAndCompute(g[o:u(y1) + 32], mm)
        out.append((((np.float32([p.pt for p in k]).reshape(-1, 2) + (.5, o + .5)) / k0 - .5).astype(np.float32), d))
    return out

def init(ref):
    global R, SC; cv2.setNumThreads(1); R = feats(ref); SC = nacti(ref, 0).shape[0] / 720

def one(snimek):
    src, dst = [], []
    for (p, d), (q, e) in zip(feats(snimek), R):
        if d is None or e is None or len(e) < 2: continue
        for m in cv2.BFMatcher().knnMatch(d, e, k=2):
            if m[0].distance < .75 * m[1].distance:
                src.append(p[m[0].queryIdx]); dst.append(q[m[0].trainIdx])
    src, dst = np.float32(src), np.float32(dst)
    H, inl = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, 2.0 * SC, maxIters=5000, confidence=.999) if len(src) >= 4 else (None, None)
    if H is None: return None, (0, 0, 0., np.nan, np.nan)                  # rozmazaný nebo zakrytý snímek, doplní se ze sousedů
    i = inl.ravel() > 0
    r = np.linalg.norm(cv2.perspectiveTransform(src[None], H)[0] - dst, axis=1)
    s = dst[:, 1] > 380 * SC
    return H, (i.sum(), (i & s).sum(), i.mean(), np.median(r[i]), np.median(r[s]) if s.any() else np.nan)

def dopln(H):
    """Snímky bez registrace převezmou nejbližší platnou, ať jeden špatný snímek neshodí celý běh. Vrací (H, čísla doplněných)."""
    ok = [i for i, h in enumerate(H) if h is not None]
    if not ok: raise SystemExit('žádný snímek nejde registrovat na referenční')
    return np.array([H[min(ok, key=lambda j: abs(j - i))] for i in range(len(H))]), [i for i, h in enumerate(H) if h is None]

if __name__ == '__main__':
    nacti(FR % REF)                                                        # chybějící referenční snímek by v Pool běh zasekl
    with Pool(JADRA, init, (FR % REF,)) as p: res = p.map(one, [FR % f for f in range(A, B + 1)], chunksize=8)
    H, chybi = dopln([r[0] for r in res]); q = np.array([r[1] for r in res])
    SC = nacti(FR % REF, 0).shape[0] / 720
    np.savez(OUT, H=H, q=q, start=A, ref=REF, scale=SC)      # scale = výška snímku / 720
    print('inliery min/med', q[:, 0].min(), np.median(q[:, 0]), '| na písku min/med', q[:, 1].min(), np.median(q[:, 1]))
    print('rezid. inlierů med/max px', np.nanmedian(q[:, 3]), np.nanmax(q[:, 3]), '| písek vč. outlierů med/max', np.nanmedian(q[:, 4]), np.nanmax(q[:, 4]))
    if chybi: print('POZOR, neregistrované snímky doplněné ze sousedů:', [A + i for i in chybi])
    c = np.float32([V['roh']]) * np.float32(SC)
    P = np.array([cv2.perspectiveTransform(c, np.linalg.inv(h))[0] for h in H])
    print('rozsah pohybu rohů px', np.ptp(P, axis=0).round(1).tolist())
    print('skok mezi snímky max px', np.abs(np.diff(P, axis=0)).max(axis=(0, 2)).round(1))
