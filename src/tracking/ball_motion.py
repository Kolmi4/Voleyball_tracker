"""Vícesnímkový detektor míče bez naučených vah.
1) snímky stabilizované do reference, 2) rozdíl proti mediánu okolních snímků,
3) kandidáti = kompaktní kruhové skvrny, 4) nejhladší dráha přes kandidáty (Viterbi 2. řádu),
5) vyřazení bodů, které neleží na lokální parabole."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); from zaber import JADRA, V, nacti
import cv2, numpy as np, pickle
from multiprocessing.pool import ThreadPool as Pool    # vlákna: snímky jsou sdílené i na Windows, kde procesy globální S nevidí
X0, Y0, W, HH = V['mic']      # výřez; všechny rozměry v 1280x720, SC je převádí na skutečné rozlišení
SC = 1.0
K = 16      # nehybné ostré hrany v pozadí umí zabrat i šest míst, s osmi se skutečný míč někdy nevešel
VMAX = 80      # nejvyšší běžná rychlost míče na snímek v 1280x720; těsně u kamery má prudký útok přes 70
ODCH = .2      # povolená odchylka od paraboly jako podíl rychlosti: míč letící ke kameře se v obraze zvětšuje a zrychluje

def load(a):
    snimek, H = a
    T = np.float64([[1, 0, -X0 * SC], [0, 1, -Y0 * SC], [0, 0, 1]])
    return cv2.warpPerspective(nacti(snimek), T @ H, (round(W * SC), round(HH * SC)), borderMode=cv2.BORDER_REPLICATE)

def disc(r):
    r *= SC; n = int(r * 1.8 + SC); y, x = np.mgrid[-n:n+1, -n:n+1]; d = np.hypot(x, y)
    i = (d <= r).astype(np.float32); o = ((d > r + SC) & (d <= r * 1.7 + SC)).astype(np.float32)
    return i / i.sum(), o / o.sum()

def median(I):
    """Totéž co np.median(I, axis=0), asi 10x rychleji: třídění výměnami přes celé snímky."""
    I = list(I); n = len(I)
    for r in range(n):
        for j in range(r % 2, n - 1, 2): I[j], I[j+1] = cv2.min(I[j], I[j+1]), cv2.max(I[j], I[j+1])
    return (I[(n - 1) // 2].astype(np.float32) + I[n // 2]) / 2

def cand(t):
    n = len(S); idx = [t + d for d in (-40, -32, -24, -16, -8, 8, 16, 24, 32, 40) if 0 <= t + d < n]
    bg = median(S[i] for i in idx)
    k = 2 * round(SC) + 1; D = cv2.GaussianBlur(np.abs(S[t].astype(np.float32) - bg).max(2), (k, k), 0)
    D = np.minimum(D, 60)                         # kontrast nad 60 už nepřidává jistotu
    best = np.full(D.shape, -1e9, np.float32)
    for r in (4, 5.5, 7, 9):
        i, o = disc(r); best = np.maximum(best, cv2.filter2D(D, -1, i) - 1.5 * cv2.filter2D(D, -1, o))
    out = []
    for _ in range(K):
        _, v, _, (x, y) = cv2.minMaxLoc(best)
        out.append((x + X0 * SC, y + Y0 * SC, v)); cv2.circle(best, (x, y), round(9 * SC), -1e9, -1)
    return out

def link(C):
    P = C[..., :2]; s = -np.clip(C[..., 2], 0, 60) / 10
    n = len(C); V = s[0][:, None] + s[1][None]; B = []
    d = np.linalg.norm(P[1][None] - P[0][:, None], axis=-1); V = V + np.where(d > VMAX, 6, 0)
    for t in range(2, n):
        acc = np.linalg.norm(P[t][None, None] - 2 * P[t-1][None, :, None] + P[t-2][:, None, None], axis=-1)
        v = np.linalg.norm(P[t][None] - P[t-1][:, None], axis=-1)
        c = V[:, :, None] + np.minimum(acc / np.maximum(5, ODCH * v), 5) + np.where(v > VMAX, 6, 0)[None]
        B.append(c.argmin(0)); V = c.min(0) + s[t][None]
    j, k = np.unravel_index(V.argmin(), V.shape); path = [k, j]
    for b in B[::-1]: path.append(b[path[-1], path[-2]])
    return np.array(path[::-1])

def track(C, smin=0):
    C = C / (SC, SC, 1)                           # dráha se hodnotí v 1280x720
    p = link(C); T = C[np.arange(len(C)), p]; ok = T[:, 2] > smin; keep = ok.copy()
    for t in np.where(ok)[0]:                     # parabola v okně před / kolem / za bodem
        best = 99
        for a, b in ((-6, 1), (-3, 4), (0, 7)):
            i = np.array([u for u in range(max(0, t+a), min(len(T), t+b)) if ok[u] and u != t])
            if len(i) >= 4:
                e = [abs(np.polyval(np.polyfit(i - t, T[i, d], 2 if len(i) > 4 else 1), 0) - T[t, d]) for d in (0, 1)]
                best = min(best, np.hypot(*e))
        v = np.hypot(*(T[t, :2] - T[t-1, :2])) if t and ok[t-1] else 0
        keep[t] = best < (max(6, ODCH * v) if v < VMAX else 6)
    return T * (SC, SC, 1), keep

def demote(C, H, a, yolox):
    """Kandidát uvnitř rámečku osoby (hlava, lokty) ztrácí 25 bodů skóre; není vyřazen, míč může být v rukou."""
    det = pickle.load(open(yolox, 'rb')); C = C.copy()
    for i, h in enumerate(H):
        q = cv2.perspectiveTransform(C[i, None, :, :2], np.linalg.inv(h))[0]
        for c, x, y, w, hh, sc in det[a + i]:
            if c == 0 and sc > .3:
                C[i, (q[:, 0] > x) & (q[:, 0] < x + w) & (q[:, 1] > y - 2 * SC) & (q[:, 1] < y + hh), 2] -= 25
    # kandidáti obecného detektoru (dobrý tam, kde míč splývá s pozadím za sítí)
    E = np.zeros((len(C), 2, 3)); E[..., :2] = C[:, :1, :2]; E[..., 2] = -50
    for i, h in enumerate(H):
        q = sorted([d for d in det[a + i] if d[0] == 32 and d[5] > .1], key=lambda d: -d[5])[:2]
        for j, d in enumerate(q): E[i, j] = (*cv2.perspectiveTransform(np.float64([[[d[1]+d[3]/2, d[2]+d[4]/2]]]), h)[0, 0], 30 + 30 * d[5])
    v = E[:, 0, 2] > 0
    for i in range(1, len(E) - 1):                # jediný vynechaný snímek (míč za nohou hráče): bod doprostřed, jinak se dráha přetrhne
        m = (E[i-1, 0, :2] + E[i+1, 0, :2]) / 2
        if v[i-1] and v[i+1] and not v[i] and np.hypot(*(E[i+1, 0, :2] - m)) < VMAX * SC and not ((np.linalg.norm(C[i, :, :2] - m, axis=1) < 15 * SC) & (C[i, :, 2] > 0)).any(): E[i, 0] = (*m, 10)
    return np.concatenate([C, E], 1)

def kandidati(snimky, H, od, do):
    """Kandidáti snímků od-do (bez do). Okolo má být v seznamu 40 snímků navíc pro medián."""
    global S
    with Pool(JADRA) as p: S = p.map(load, zip(snimky, H)); return p.map(cand, range(od, do))

def run(motion, out, yolox):
    global SC
    z = np.load(motion); a = int(z['start']); H = z['H']; SC = float(z['scale']); C, n = [], len(H)
    for c in range(0, n, 400):                    # po kusech, aby se do paměti vešel i celý zápas
        lo, hi, do = max(0, c - 40), min(n, c + 440), min(n, c + 400); C += kandidati([f'data/frames/{a + i:05d}.jpg' for i in range(lo, hi)], H[lo:hi], c - lo, do - lo)
    draha(np.array(C, np.float64), H, a, out, yolox)

def draha(C, H, a, out, yolox):
    np.save(out.replace('.pkl', '_cand.npy'), C)
    T, keep = track(demote(C, H, a, yolox))
    R = {}
    for i, h in enumerate(H):
        q = cv2.perspectiveTransform(np.float64([[T[i, :2]]]), np.linalg.inv(h))[0, 0]
        if keep[i]: R[a + i] = (*q, T[i, 2])
    pickle.dump(R, open(out, 'wb')); print(len(R), 'z', len(H), 'snímků s míčem')

if __name__ == '__main__': cv2.setNumThreads(1); run(*sys.argv[1:4])
