"""Vícesnímkový detektor míče bez naučených vah.
1) snímky stabilizované do reference, 2) rozdíl proti mediánu okolních snímků,
3) kandidáti = kompaktní kruhové skvrny, 4) nejhladší dráha přes kandidáty (Viterbi 2. řádu),
5) vyřazení bodů, které neleží na lokální parabole."""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); from zaber import V, nacti
import cv2, functools, numpy as np, pickle
from multiprocessing.pool import ThreadPool as Pool    # vlákna: snímky jsou sdílené i na Windows, kde procesy globální S nevidí
X0, Y0, W, HH = V['mic']      # výřez; všechny rozměry v 1280x720, SC je převádí na skutečné rozlišení
SC = 1.0
BLOK, OKOLI = 8, 48      # snímků se společným pozadím; snímky okolo potřebné pro pozadí
K = 16      # nehybné ostré hrany v pozadí umí zabrat i šest míst, s osmi se skutečný míč někdy nevešel
VMAX = 80      # nejvyšší běžná rychlost míče na snímek v 1280x720; těsně u kamery má prudký útok přes 70
S = []      # naposled načtené snímky, viz kandidati
ODCH = .2      # povolená odchylka od paraboly jako podíl rychlosti: míč letící ke kameře se v obraze zvětšuje a zrychluje

def load(a):
    snimek, H = a
    T = np.float64([[1, 0, -X0 * SC], [0, 1, -Y0 * SC], [0, 0, 1]])
    return cv2.warpPerspective(nacti(snimek), T @ H, (round(W * SC), round(HH * SC)), borderMode=cv2.BORDER_REPLICATE)

@functools.cache
def jadra(sc):
    """Filtry pro míč o poloměru 4 až 9 bodů: průměr uvnitř kruhu minus 1.5x průměr prstence kolem."""
    J = []
    for r in (4, 5.5, 7, 9):
        r *= sc; n = int(r * 1.8 + sc); y, x = np.mgrid[-n:n+1, -n:n+1]; d = np.hypot(x, y)
        i = (d <= r).astype(np.float32); o = ((d > r + sc) & (d <= r * 1.7 + sc)).astype(np.float32); J.append(i / i.sum() - 1.5 * o / o.sum())
    return J

@functools.cache
def spektra(sc, h, w):
    """Filtry pro obraz h x w ve frekvencích: (okraj, rozměry s okrajem, spektra)."""
    o = len(jadra(sc)[-1]) // 2; h, w = (cv2.getOptimalDFTSize(n + 2 * o) for n in (h, w)); A = []
    for j in jadra(sc): B = np.zeros((h, w), np.float32); B[:len(j), :len(j)] = j; A.append(cv2.dft(np.roll(B, (-(len(j) // 2),) * 2, (0, 1))))
    return o, h, w, A

def nejlepsi(D, sc):
    """Největší skóre ze všech filtrů v každém bodě. Totéž co cv2.filter2D pro každý zvlášť, ale dvakrát rychleji: obraz se do frekvencí převádí jen jednou."""
    o, h, w, A = spektra(sc, *D.shape); F = cv2.dft(cv2.copyMakeBorder(D, o, h - o - D.shape[0], o, w - o - D.shape[1], cv2.BORDER_REFLECT_101))
    return functools.reduce(cv2.max, (cv2.idft(cv2.mulSpectrums(F, a, 0), flags=cv2.DFT_SCALE | cv2.DFT_REAL_OUTPUT)[o:o+D.shape[0], o:o+D.shape[1]] for a in A))

@functools.cache
def posunuta(sc, w):
    """Filtry posunuté na všechna místa do w bodů od středu výřezu, každý jako sloupec: skóre všech míst je pak jeden součin matic. Vrací (w, půlka výřezu, filtry)."""
    m = len(jadra(sc)[-1]) // 2 + w; A = []
    for j in jadra(sc):
        for i in range((2 * w + 1) ** 2): y, x = divmod(i, 2 * w + 1); h = m - w - len(j) // 2; B = np.zeros((2 * m + 1,) * 2, np.float32); B[y+h:y+h+len(j), x+h:x+h+len(j)] = j; A.append(B.ravel())
    return w, m, np.array(A).T

def median(I):
    """Totéž co np.median(I, axis=0), asi 20x rychleji: třídění sousedů přes celé obrazy, všechny dvojice najednou."""
    I = np.array(I); n = len(I)
    for r in range(n): a, b = I[r % 2:n - 1:2], I[r % 2 + 1::2]; m = np.minimum(a, b); np.maximum(a, b, out=b); a[...] = m
    return (I[(n - 1) // 2].astype(np.float32) + I[n // 2]) / 2

def pozadi(b):
    """Obraz bez míče společný pro BLOK snímků od čísla b: medián snímků aspoň 8 daleko od každého z nich. Po pruzích, které se vejdou do mezipaměti procesoru, je několikrát rychlejší."""
    s = b + BLOK // 2; I = [S[s + d] for d in (-44, -36, -28, -20, -12, 12, 20, 28, 36, 44) if 0 <= s + d < len(S)]
    return cv2.convertScaleAbs(np.concatenate([median([i[y:y+64] for i in I]) for y in range(0, len(I[0]), 64)]))

def cand(t):
    k = 2 * round(SC) + 1; b, g, r = cv2.split(cv2.absdiff(S[t], BG[t // BLOK])); D = cv2.GaussianBlur(cv2.max(cv2.max(b, g), r).astype(np.float32), (k, k), 0)
    D = cv2.min(D, 60)                            # kontrast nad 60 už nepřidává jistotu
    # nadějná místa ve zmenšeném obrazu, skóre a poloha pak přesně v okolí každého z nich
    z = SC / .75; best = nejlepsi(cv2.resize(D, None, fx=1/z, fy=1/z, interpolation=cv2.INTER_AREA), .75)
    w, m, J = posunuta(SC, int(np.ceil(2 * z))); E = cv2.copyMakeBorder(D, m, m, m, m, cv2.BORDER_REFLECT_101); L, C, out = [], [], []
    for _ in range(K + 8):
        _, _, _, (x, y) = cv2.minMaxLoc(best); cv2.circle(best, (x, y), round(9 * .75), -1e9, -1)
        L.append([min(round((v + .5) * z - .5), n - 1) for v, n in ((x, D.shape[1]), (y, D.shape[0]))])
    Q = (np.array([E[y:y+2*m+1, x:x+2*m+1].ravel() for x, y in L]) @ J).reshape(len(L), -1, (2 * w + 1) ** 2).max(1)
    for (x, y), q in zip(L, Q): i, k = divmod(int(q.argmax()), 2 * w + 1); C.append((x + k - w + X0 * SC, y + i - w + Y0 * SC, float(q[i * (2 * w + 1) + k])))
    for c in sorted(C, key=lambda c: -c[2]):
        if len(out) < K and all(np.hypot(c[0] - o[0], c[1] - o[1]) > 9 * SC for o in out): out.append(c)
    return out + [(*out[-1][:2], -1e9)] * (K - len(out))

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

@functools.cache
def vahy(i):
    """Váhy bodů v časech i: jejich součet dá hodnotu vyrovnané paraboly (ze čtyř bodů přímky) v čase 0."""
    return np.linalg.pinv(np.vander(i, 3 if len(i) > 4 else 2))[-1]

def track(C, smin=0):
    C = C / (SC, SC, 1)                           # dráha se hodnotí v 1280x720
    p = link(C); T = C[np.arange(len(C)), p]; ok = T[:, 2] > smin; keep = ok.copy()
    for t in np.where(ok)[0].tolist():            # parabola v okně před / kolem / za bodem
        best = 99
        for a, b in ((-6, 1), (-3, 4), (0, 7)):
            i = [u for u in range(max(0, t+a), min(len(T), t+b)) if ok[u] and u != t]
            if len(i) >= 4: best = min(best, np.hypot(*(vahy(tuple(u - t for u in i)) @ T[i, :2] - T[t, :2])))
        v = np.hypot(*(T[t, :2] - T[t-1, :2])) if t and ok[t-1] else 0
        keep[t] = best < (max(6, ODCH * v) if v < VMAX else 6)
    return T * (SC, SC, 1), keep

def demote(C, H, a, yolox):
    """Kandidát uvnitř rámečku osoby (hlava, lokty) ztrácí 25 bodů skóre; není vyřazen, míč může být v rukou."""
    det = pickle.load(open(yolox, 'rb')) if isinstance(yolox, str) else yolox; C = C.copy()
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

def kandidati(snimky, H, od, do, hotovo=0):
    """Kandidáti snímků od-do (bez do). Okolo má být v seznamu OKOLI snímků navíc pro medián a začátek má být násobek BLOK, ať vyjde totéž i po kusech.
    hotovo = kolik snímků ze začátku seznamu bylo na konci toho minulého, ty se znovu nenačítají. Víc než dvě vlákna práci neurychlí, jen se navzájem brzdí."""
    global S, BG
    with Pool(2) as p: S = S[len(S) - hotovo:] + p.map(load, zip(snimky[hotovo:], H[hotovo:])); BG = [None] * (od // BLOK) + p.map(pozadi, range(od // BLOK * BLOK, do, BLOK)); return p.map(cand, range(od, do))

def nejiste(C, H, osoby):
    """Snímky, kde má míč hledat i detektor: do vteřiny od letu, ale samotný pohyb ho tam nemá jistý. C, H a osoby pro stejný úsek od snímku 0.
    Vrací {snímek: kde v něm míč asi je, nebo None, když ho poblíž nic jistého nenapoví}."""
    from udalosti import flights
    T, keep = track(demote(C, H, 0, osoby)[:, :K]); F = np.where(keep)[0]; u = np.zeros(len(C), bool)
    for l in flights(F, T[F, :2] / SC): u[max(0, l['a'] - 30):l['b'] + 31] = True
    j = keep & (T[:, 2] >= 25); J = np.where(j)[0]; out = {}
    for f in np.where(u & ~(j & np.r_[True, j[:-1]] & np.r_[j[1:], True]))[0]:
        i = np.searchsorted(J, f); o = J[max(0, i - 1):i + 1] if i < len(J) and J[i] != f else J[i:i+1]      # nejbližší jisté snímky před a po
        out[int(f)] = cv2.perspectiveTransform(np.float64([[[np.interp(f, o, T[o, d]) for d in (0, 1)]]]), np.linalg.inv(H[f]))[0, 0] if len(o) and np.ptp(o) <= 12 and abs(o - f).max() <= 12 and (len(o) == 2 or o[0] == f) else None
    return out

def run(motion, out, yolox):
    global SC
    z = np.load(motion); a = int(z['start']); H = z['H']; SC = float(z['scale']); C, n = [], len(H)
    for c in range(0, n, 400):                    # po kusech, aby se do paměti vešel i celý zápas
        lo, hi, do = max(0, c - OKOLI), min(n, c + 400 + OKOLI), min(n, c + 400); C += kandidati([f'data/frames/{a + i:05d}.jpg' for i in range(lo, hi)], H[lo:hi], c - lo, do - lo)
    draha(np.array(C, np.float64), H, a, out, yolox)

def polohy(C, H, a, yolox):
    """{snímek: (x, y, skóre)} míče v bodech snímku; C a H začínají snímkem a."""
    T, keep = track(demote(C, H, a, yolox)); return {a + i: (*cv2.perspectiveTransform(np.float64([[T[i, :2]]]), np.linalg.inv(H[i]))[0, 0], T[i, 2]) for i in np.where(keep)[0].tolist()}

def draha(C, H, a, out, yolox):
    np.save(out.replace('.pkl', '_cand.npy'), C); R = polohy(C, H, a, yolox)
    pickle.dump(R, open(out, 'wb')); print(len(R), 'z', len(H), 'snímků s míčem')

if __name__ == '__main__': cv2.setNumThreads(1); run(*sys.argv[1:4])
