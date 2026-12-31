"""Oprava prohozených hráčů podle vzhledu. Spoluhráči se v poloze pletou (křížení, odchod ze záběru), oblečení zůstává.
Rozdíl vzhledu dvojice se zjistí z celého videa bez ručního zadání: hlavní směr rozdílů mezi dvěma současně viditelnými hráči.
Jména platí podle začátku videa, kde 1 = vlevo a 2 = vpravo. Použití: identita.py players.pkl výstup.pkl [složka snímků]"""
import os, sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); from zaber import nacti
import cv2, numpy as np, pickle, sys
from concurrent.futures import ThreadPoolExecutor
SWITCH, CLIP = 12.0, 2.0      # cena změny označení, největší váha jednoho snímku

def vzhled(im, b):
    """Mřížka 8x4 přes rámeček: průměr a rozptyl barev (Lab)."""
    x, y, w, h = b[:4]; c = im[max(0, int(y)):int(y + h), max(0, int(x)):int(x + w)]
    if min(c.shape[:2]) < 12: return None
    c = cv2.cvtColor(cv2.resize(c, (32, 64), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB).astype(np.float32)
    c = c.reshape(8, 8, 4, 8, 3).transpose(0, 2, 1, 3, 4).reshape(32, 64, 3)
    return np.concatenate([c.mean(1).ravel(), c.std(1).ravel()])

def vzhledy(R, slozka):
    def one(f):
        im = nacti(f'{slozka}/{f:05d}.jpg'); return f, {k: v for k, (b, _) in R[f].items() if (v := vzhled(im, b)) is not None}
    with ThreadPoolExecutor(4) as ex: return dict(ex.map(one, R))

def navaznost(R, fs, ids):
    """Cena, když si dvojice snímků ponechá / změní stav: stejný rámeček má patřit stejnému hráči."""
    B = np.array([[R[f][k][0][:4] if k in R[f] else (0, 0, 0, 0) for k in ids] for f in fs], float); a, b = B[:-1, :, None], B[1:, None]      # a[snímek, kdo předtím, 1], b[snímek, 1, kdo teď]
    w, h = (np.maximum(0, np.minimum(a[..., i] + a[..., i+2], b[..., i] + b[..., i+2]) - np.maximum(a[..., i], b[..., i])) for i in (0, 1))
    p = w * h; p = p / np.maximum(1e-9, a[..., 2] * a[..., 3] + b[..., 2] * b[..., 3] - p); m = p.argmax(1); ok = (p.max(1) > .3) & (np.diff(fs)[:, None] <= 5); T = np.zeros((len(fs), 2))
    for j, stejny in enumerate((m != [0, 1], m == [0, 1])): T[1:, j] = SWITCH * (ok & stejny).any(1)      # stejné označení = změna stavu se platí, jiné = platí se ponechání
    return T

def prohozeni(X, R, ids):
    """Pro každý snímek 0/1, zda jsou označení prohozená. Viterbi nad skóre vzhledu, model se zpřesní podle výsledku."""
    p, q = ids; fs = sorted(X); both = [f for f in fs if p in X[f] and q in X[f]]
    if len(both) < 30: return {f: 0 for f in fs}, 0.
    A, B = np.array([X[f][p] for f in both]), np.array([X[f][q] for f in both]); D = A - B
    al = np.concatenate([A, B]); mid = al.mean(0); sd = al.std(0) + 1
    w = np.linalg.eigh((D / sd).T @ (D / sd))[1][:, -1] / sd
    T = navaznost(R, fs, ids).tolist(); st = None; nic = np.zeros_like(A[0])
    V = np.array([[X[f].get(k, nic) for k in ids] for f in fs]); je = np.array([[(k in X[f]) * g for k, g in ((p, 1.), (q, -1.))] for f in fs]); je /= np.abs(je).sum(1, keepdims=True); oba = np.abs(je).max(1) < 1
    for it in range(6):
        s = ((V @ w - mid @ w) * je).sum(1); v = np.clip(s / (np.median(np.abs(s[oba])) + 1e-9), -CLIP, CLIP) / 2; minule = st
        # Viterbi: skóre > 0 = označení sedí
        c, d, bk = 0., 0., []
        for e, (t0, t1) in zip(v.tolist(), T): bk.append((int(c + t0 > d + t1), int(d + t0 <= c + t1))); c, d = min(c + t0, d + t1) - e, min(d + t0, c + t1) + e
        j = int(d < c); st = {}
        for f, b in zip(fs[::-1], bk[::-1]): st[f] = j; j = b[j]
        if st == minule: break                                              # další kolo by vyšlo stejně
        z = np.array([1 - 2 * st[f] for f in both])[:, None]; P1, P2 = np.where(z > 0, A, B), np.where(z > 0, B, A)
        m1, m2 = P1.mean(0), P2.mean(0); C = (np.cov(P1.T) + np.cov(P2.T)) / 2
        C = .7 * C + .3 * np.diag(np.diag(C)) + np.eye(len(C)); w = np.linalg.solve(C, m1 - m2); mid = (m1 + m2) / 2
    first = [st[f] for f in both[:5]]                                  # jména podle úplného začátku: 1 = vlevo, 2 = vpravo
    if np.mean(first) > .5: st = {f: 1 - v for f, v in st.items()}
    r = np.concatenate([(P1 - mid) @ w, -(P2 - mid) @ w]); return st, float((r > 0).mean())

def oprav(R, X):
    out = {f: dict(v) for f, v in R.items()}; info = {}
    for ids in (('A1', 'A2'), ('B1', 'B2')):
        Y = {f: {k: v for k, v in x.items() if k in ids} for f, x in X.items()}
        st, acc = prohozeni({f: y for f, y in Y.items() if y}, R, ids); n = {ids[0]: ids[1], ids[1]: ids[0]}
        for f, v in st.items():
            if v:
                o = {n[k]: R[f][k] for k in ids if k in R[f]}
                for k in ids: out[f].pop(k, None)
                out[f].update(o)
        info[ids[0][0]] = (acc, sum(st.values()))
    return out, info

if __name__ == '__main__':
    R = pickle.load(open(sys.argv[1], 'rb')); X = vzhledy(R, sys.argv[3] if len(sys.argv) > 3 else 'data/frames'); O, info = oprav(R, X)
    pickle.dump(O, open(sys.argv[2], 'wb'))
    for k, (acc, n) in info.items(): print(f'tým {k}: vzhled rozliší {acc:.1%} snímků, opraveno {n} z {len(R)} snímků')
