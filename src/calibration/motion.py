"""Pohyb kamery: homografie každého snímku na referenční snímek (SIFT + RANSAC).
Každý snímek se registruje přímo na referenci, takže se nehromadí drift."""
import sys, numpy as np, cv2
from multiprocessing import Pool
FR, REF = 'data/frames/%05d.jpg', int(sys.argv[4]) if len(sys.argv) > 4 else 460
A, B, OUT = (int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]) if len(sys.argv) > 3 else (240, 689, 'out/motion.npz')

def feats(f):
    g = cv2.imread(FR % f, 0)
    m = np.full(g.shape, 255, np.uint8)
    m[300:560, 430:880] = 0              # oblast hráčů
    m[:, :60] = 0; m[:180, :120] = 0     # okraj / prst
    # polovina bodů z haly, polovina z písku, aby registrace nepreferovala jen strop
    out = []
    for y0, y1, n in ((0, 380, 2500), (380, 720, 2500)):
        mm = np.zeros_like(m); mm[y0:y1] = m[y0:y1]
        k, d = cv2.SIFT_create(n, contrastThreshold=.01).detectAndCompute(g, mm)
        out.append((np.float32([p.pt for p in k]), d))
    return out

def init():
    global R; cv2.setNumThreads(1); R = feats(REF)

def one(f):
    src, dst = [], []
    for (p, d), (q, e) in zip(feats(f), R):
        for m in cv2.BFMatcher().knnMatch(d, e, k=2):
            if m[0].distance < .75 * m[1].distance:
                src.append(p[m[0].queryIdx]); dst.append(q[m[0].trainIdx])
    src, dst = np.float32(src), np.float32(dst)
    H, inl = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, 2.0, maxIters=5000, confidence=.999)
    i = inl.ravel() > 0
    r = np.linalg.norm(cv2.perspectiveTransform(src[None], H)[0] - dst, axis=1)
    s = dst[:, 1] > 380
    return H, (i.sum(), (i & s).sum(), i.mean(), np.median(r[i]), np.median(r[s]) if s.any() else -1)

if __name__ == '__main__':
    with Pool(4, init) as p: res = p.map(one, range(A, B + 1), chunksize=8)
    H = np.array([r[0] for r in res]); q = np.array([r[1] for r in res])
    np.savez(OUT, H=H, q=q, start=A, ref=REF)
    print('inliery min/med', q[:, 0].min(), np.median(q[:, 0]), '| na písku min/med', q[:, 1].min(), np.median(q[:, 1]))
    print('rezid. inlierů med/max px', np.median(q[:, 3]), q[:, 3].max(), '| písek vč. outlierů med/max', np.median(q[:, 4]), q[:, 4].max())
    c = np.float32([[[144, 626], [1175, 614], [748, 365], [520, 367]]])
    P = np.array([cv2.perspectiveTransform(c, np.linalg.inv(h))[0] for h in H])
    print('rozsah pohybu rohů px', np.ptp(P, axis=0).round(1).tolist())
    print('skok mezi snímky max px', np.abs(np.diff(P, axis=0)).max(axis=(0, 2)).round(1))
