"""Pohyb kamery: homografie každého snímku na referenční snímek, zvlášť podle zdi a stropu (H) a podle písku (Hz).
Když se kamera posune do strany, hýbe se písek v obraze jinak než zeď: polohy na kurtu patří k písku, míč se hledá proti zdi.
Body referenčního snímku se v dalších snímcích sledují (optický tok), první snímek každého bloku a ztracené snímky srovná SIFT.
Vždy se srovnává přímo s referencí, takže se nehromadí drift."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); from zaber import JADRA, V, nacti
import numpy as np, cv2
from multiprocessing import Pool
VZ = min(p[1] for p in V['roh']); PASY = ((0, VZ - 20), (VZ - 5, 720))      # zeď a strop nad vzdálenější čárou, písek od ní dolů
BLOK, MIN = 40, 40      # snímků sledovaných za sebou; kolik bodů musí sedět
FR, REF = 'data/frames/%05d.jpg', int(sys.argv[4]) if len(sys.argv) > 4 else 460
A, B, OUT = (int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]) if len(sys.argv) > 3 else (240, 689, 'out/motion.npz')

def feats(snimek):
    g = nacti(snimek, 0); k0 = min(1, 720 / g.shape[0]); s = g.shape[0] * k0 / 720; u = lambda v: round(v * s)      # rozměry níže jsou v 1280x720
    if k0 < 1: g = cv2.resize(g, None, fx=k0, fy=k0, interpolation=cv2.INTER_AREA)      # 720p stačí, čára sedí stejně jako z 1080p
    m = np.full(g.shape, 255, np.uint8)
    x0, y0, x1, y1 = V['hraci']; m[u(y0):u(y1), u(x0):u(x1)] = 0              # oblast hráčů
    m[:, :u(60)] = 0; m[:u(180), :u(120)] = 0     # okraj / prst
    out = []
    for y0, y1 in PASY:
        o = max(0, u(y0) - 32); mm = m[o:u(y1) + 32].copy(); mm[:u(y0) - o] = 0; mm[u(y1) - o:] = 0      # výřez, ne jen maska: SIFT vybírá nejsilnější body ještě před maskou
        k, d = cv2.SIFT_create(1000, contrastThreshold=.01).detectAndCompute(g[o:u(y1) + 32], mm)
        out.append((((np.float32([p.pt for p in k]).reshape(-1, 2) + (.5, o + .5)) / k0 - .5).astype(np.float32), d))
    return out

def sedy(snimek): return cv2.resize(nacti(snimek, 0), (1280, 720), interpolation=cv2.INTER_AREA)

def init(ref):
    global R, SC, REFG, B; cv2.setNumThreads(1); R = feats(ref); SC = nacti(ref, 0).shape[0] / 720; REFG = sedy(ref); B = []
    x0, y0, x1, y1 = V['hraci']
    for a, b in PASY:
        m = np.zeros((720, 1280), np.uint8); m[int(a):int(b), 60:] = 255; m[y0:y1, x0:x1] = 0; m[:180, :120] = 0
        p = cv2.goodFeaturesToTrack(REFG, 400, .005, 9, mask=m, blockSize=5); B.append(np.zeros((0, 1, 2), np.float32) if p is None else p)

def homografie(src, dst, thr):
    H, inl = cv2.findHomography(src, dst, cv2.USAC_MAGSAC, thr, maxIters=5000, confidence=.999) if len(src) >= 4 else (None, None)
    return (None, 0) if H is None else (H, int(inl.sum()))

def registruj(snimek):
    """Srovnání bez předchozího snímku: [(H, počet sedících bodů)] pro zeď a písek."""
    out = []
    for (p, d), (q, e) in zip(feats(snimek), R):
        M = [] if d is None or e is None or len(e) < 2 else [m[0] for m in cv2.BFMatcher().knnMatch(d, e, k=2) if m[0].distance < .75 * m[1].distance]
        H, n = homografie(np.float32([p[m.queryIdx] for m in M]), np.float32([q[m.trainIdx] for m in M]), 2. * SC); out.append((H, n) if n >= MIN else (None, 0))
    return out

def sleduj(g, G):
    """Totéž pro snímek, který navazuje na předchozí: G = kde v něm asi jsou body reference."""
    st = np.concatenate([cv2.perspectiveTransform(b, h) if len(b) else b for b, h in zip(B, G)]).astype(np.float32); od = 0; out = []
    c, ok, _ = cv2.calcOpticalFlowPyrLK(REFG, g, np.concatenate(B), st.copy(), winSize=(21, 21), maxLevel=2, criteria=(3, 20, .03), flags=cv2.OPTFLOW_USE_INITIAL_FLOW)
    for b in B: k = ok[od:od+len(b), 0] > 0; H, n = homografie(c[od:od+len(b)][k], b[k], 2.); od += len(b); out.append((H, n) if n >= MIN else (None, 0))
    return out

def blok(snimky, H0=None):
    """Snímky jdoucí po sobě: [(dvojice H ze zdi a z písku nebo None, (počty sedících bodů))]. H0 = dvojice z některého blízkého předchozího snímku: se stativem platí pořád, takže SIFT není potřeba."""
    A = np.float64([[SC, 0, .5 * SC - .5], [0, SC, .5 * SC - .5], [0, 0, 1]]); Ai = np.linalg.inv(A); inv = lambda H: [Ai @ np.linalg.inv(q) @ A for q in H]; G, out = None if H0 is None else inv(H0), []      # A převádí 1280x720 na body snímku
    for s in snimky:
        h = sleduj(sedy(s), G) if G is not None else [(None, 0)] * 2; h = [(None, 0) if q is None else (A @ q @ Ai, n) for q, n in h]
        if any(q is None for q, _ in h): h = [a if a[0] is not None else b for a, b in zip(h, registruj(s))]
        H = [q if q is not None else h[1 - i][0] for i, (q, _) in enumerate(h)]      # co nejde srovnat samo, převezme druhé srovnání
        if H[0] is None: G = None; out.append((None, (0, 0))); continue              # rozmazaný nebo zakrytý snímek, doplní se ze sousedů
        G = inv(H); out.append((np.array(H), tuple(n for _, n in h)))
    return out

def dopln(H):
    """Snímky bez registrace převezmou nejbližší platnou, ať jeden špatný snímek neshodí celý běh. Vrací (H, čísla doplněných)."""
    ok = [i for i, h in enumerate(H) if h is not None]
    if not ok: raise SystemExit('žádný snímek nejde registrovat na referenční')
    return np.array([H[min(ok, key=lambda j: abs(j - i))] for i in range(len(H))]), [i for i, h in enumerate(H) if h is None]

if __name__ == '__main__':
    nacti(FR % REF)                                                        # chybějící referenční snímek by v Pool běh zasekl
    with Pool(JADRA, init, (FR % REF,)) as p: L = [FR % f for f in range(A, B + 1)]; res = sum(p.map(blok, [L[i:i+BLOK] for i in range(0, len(L), BLOK)], chunksize=1), [])
    H, chybi = dopln([r[0] for r in res]); q = np.array([r[1] for r in res]); H, Hz = H[:, 0], H[:, 1]
    SC = nacti(FR % REF, 0).shape[0] / 720
    np.savez(OUT, H=H, Hz=Hz, q=q, start=A, ref=REF, scale=SC)      # scale = výška snímku / 720
    print('sedících bodů min/med: zeď', q[:, 0].min(), np.median(q[:, 0]), '| písek', q[:, 1].min(), np.median(q[:, 1]))
    if chybi: print('POZOR, neregistrované snímky doplněné ze sousedů:', [A + i for i in chybi])
    c = np.float32([V['roh']]) * np.float32(SC)
    P = np.array([cv2.perspectiveTransform(c, np.linalg.inv(h))[0] for h in Hz])
    print('rozsah pohybu rohů px', np.ptp(P, axis=0).round(1).tolist())
    print('skok mezi snímky max px', np.abs(np.diff(P, axis=0)).max(axis=(0, 2)).round(1))
