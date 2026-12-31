"""Události výměny z dráhy míče a poloh hráčů: doteky, kdo se dotkl, podání, konec výměny a návrh, kdo získal bod.
1) dráha míče se rozdělí na úseky volného letu (paraboly), zlom mezi nimi = dotek,
2) hráč se vybere podle vzdálenosti rukou od míče, podle zdánlivého zrychlení míče (dál od kamery padá v pixelech pomaleji)
   a podle pravidel (nikdo dvakrát po sobě, nejvýš 3 doteky na straně).
Souřadnice v 1280x720 referenčního snímku. Použití: udalosti.py motion.npz ball_motion.pkl players.pkl výstup.json"""
import cv2, functools, json, numpy as np, pickle, sys
from zaber import V, zem
FPS = 30000 / 1001
SIG, CAP, LAM, MAXL, MINL = 2.0, 9.0, 40.0, 100, 5
SKOK = 100      # víc bodů za snímek míč neuletí, dráha tedy přeskočila na jinou věc a let tím končí

def fit(t, P, m):
    """Paraboly s jedním převážením, aby je nepokazil osamocený špatný bod. Řádek t = jeden úsek, m = které body P do něj patří. Vrací ceny a koeficienty."""
    A = (t[..., None] / MAXL) ** np.arange(3); w = m.astype(float)         # čas v násobcích MAXL, ať je soustava dobře podmíněná
    for _ in range(2):
        B = A * (w * w)[..., None]; c = np.linalg.solve(B.transpose(0, 2, 1) @ A, B.transpose(0, 2, 1) @ P)
        e = ((A @ c - P) ** 2).sum(2) / SIG ** 2; w = m / (1 + e / 4)
    return (np.minimum(e, CAP) * m).sum(1), c / MAXL ** np.arange(3.)[:, None]

@functools.lru_cache(maxsize=2000)                                         # okno dráhy se posouvá po kouskách, většina úseků už se počítala minule
def useky_do(F, P):
    """Ceny a koeficienty parabol, které začínají v kterémkoli bodě a končí v posledním. F (od nuly) a P jako bajty."""
    F = np.frombuffer(F, np.int64); return fit((F - F[:len(F) - MINL + 1, None]).astype(float), np.frombuffer(P).reshape(-1, 2), np.arange(len(F)) >= np.arange(len(F) - MINL + 1)[:, None])

def segments(F, P):
    """Rozdělení na paraboly s nejmenší cenou. Vrací [(první, poslední index, koeficienty)]. Přes přeskok dráhy žádná nevede, takže se každý kus mezi přeskoky řeší zvlášť."""
    M = [0, *(np.where(np.linalg.norm(np.diff(P, axis=0), axis=1) > SKOK * np.diff(F))[0] + 1).tolist(), len(F)] if len(F) else []
    return [(a + i, a + j, k) for a, b in zip(M, M[1:]) for i, j, k in kus(np.int64(F[a:b]).tobytes(), np.float64(P[a:b]).tobytes())]

@functools.lru_cache(maxsize=None)                                         # při průběžném vyhodnocení se hotové kusy nepočítají znovu
def kus(F, P):
    """Dynamické programování na kusu dráhy bez přeskoku, F a P jako bajty."""
    F = np.frombuffer(F, np.int64); P = np.frombuffer(P).reshape(-1, 2); n = len(F); best = np.full(n + 1, np.inf); best[0] = 0; prev = [None] * (n + 1)
    for j in range(1, n + 1):
        best[j], prev[j] = best[j-1] + 1e6, (j - 1, None)                  # bod, který do žádného úseku nejde dát (krátká nebo osamocená dráha), se vynechá
        i = max(0, j - MAXL, np.searchsorted(F, F[j-1] - MAXL))
        if j - i < MINL: continue
        c, k = useky_do((F[i:j] - F[i]).tobytes(), P[i:j].tobytes()); c = c + best[i:j-MINL+1] + LAM; m = c.argmin()
        if c[m] < best[j]: best[j] = c[m]; prev[j] = (i + m, k[m])
    out = []; j = n
    while j > 0:
        i, k = prev[j]
        if k is not None: out.append((i, j - 1, k))
        j = i
    return out[::-1]

pohyb = lambda motion: np.load(motion) if isinstance(motion, str) else motion

def load(motion, ball):
    """motion a ball jsou soubory, nebo už načtená data z nich."""
    z = pohyb(motion); a, H, SC = int(z['start']), z['H'], float(z['scale']); B = pickle.load(open(ball, 'rb')) if isinstance(ball, str) else ball
    F = np.array(sorted(B)); P = np.array([cv2.perspectiveTransform(np.float64([[B[f][:2]]]), H[f - a])[0, 0] / SC for f in F])
    return a, H, SC, F, P

G = cv2.getPerspectiveTransform(np.float32(V['roh']), np.float32([[0, 0], [8, 0], [8, 16], [0, 16]])); GI = np.linalg.inv(G)
IDS = ('A1', 'A2', 'B1', 'B2')
PRES = {1: 1.0, 2: .5, 3: 0., 4: 0.}; CTYRI = 2.0      # cena přeletu po 1., 2. a 3. doteku: týmy většinou hrají na tři; čtvrtý dotek je chyba, tedy vzácný
warp = lambda M, p: cv2.perspectiveTransform(np.float64([[p]]), M)[0, 0]

def gexp(y):
    """Očekávané zrychlení míče v px/snímek^2 ve hloubce y metrů: měřítko z šířky kurtu v obraze."""
    y = float(np.clip(y, -3, 19)); return np.linalg.norm(warp(GI, (8, y)) - warp(GI, (0, y))) / 8 * 9.81 / FPS ** 2

def za_carou(Q):
    """První bod dráhy za koncovou čárou u kamery. Míč ve vzduchu se na písek promítá dál od kamery, než opravdu je, takže je za čárou jistě. Pod -3 m jde o míč nad obzorem."""
    return next(((q[0], min(q[1], -.1)) for q in Q if -3 < q[1] < 0), None)      # -0.1: zaokrouhlení nesmí z autu udělat čáru

def dolet(F, P, t, p, v):
    """Kde míč po konci letu v čase t opravdu dopadl: prudký útok ke kameře zrychluje víc než parabola, takže dráha pokračuje, dokud míč neztratí rychlost v dolů."""
    for f, q in zip(F, P):
        if f <= t: continue
        u = (q - p) / (f - t)
        if f - t > 2 or u[1] < max(3, .8 * v) or np.linalg.norm(u) > SKOK: break
        t, p, v = f, q, u[1]
    return t, p

def lezi(Q, k):
    """Místo míče, který po doteku hráče k zůstal na jeho půlce (polohy Q v metrech z další vteřiny bez letu): spadl na zem, nebo ho někdo chytil."""
    q = [m for m in Q if -1 < m[0] < 9 and (-1 < m[1] < 7.5 if k[0] == 'A' else 8.5 < m[1] < 17)]; return tuple(np.median(q, axis=0)) if len(q) >= 25 else None

def flights(F, P):
    """Lety mezi zlomy: (začátek, konec, g na začátku, g na konci, rychlost na začátku a konci). Navazující paraboly se spojí."""
    L = []
    for i, j, k in segments(F, P):
        g, n = 2 * k[2][1], F[j] - F[i]
        if not .2 < g < 4 or n < 5: continue                       # držený míč, chycení, šum; prudký útok ke kameře má v obraze přes 2
        if np.median(np.linalg.norm(P[i:j+1] - np.median(P[i:j+1], axis=0), axis=1)) < 3: continue      # nehybný bod v pozadí
        v0, v1 = k[1], k[1] + 2 * k[2] * n
        if L and F[i] - L[-1]['b'] <= 6 and np.linalg.norm(P[i] - L[-1]['p1']) <= SKOK * (F[i] - L[-1]['b']):
            t = (F[i] - L[-1]['b']) / 2; a = L[-1]
            if np.linalg.norm(v0 - a['v1'] - t * (a['g1'] + g) * np.array([0, 1])) < 4:
                a.update(b=int(F[j]), g1=g, v1=v1, p1=P[j]); continue
        L.append(dict(a=int(F[i]), b=int(F[j]), g0=g, g1=g, v0=v0, v1=v1, p0=P[i], p1=P[j]))
    return L

def analyze(motion, ball, players):
    a, H, SC, F, P = load(motion, ball); PL = pickle.load(open(players, 'rb')) if isinstance(players, str) else players; L = flights(F, P); Hz = zem(pohyb(motion)); S = np.diag([SC, SC, 1])
    if not L: return [], []
    def po(t, n): i, j = np.searchsorted(F, [t, t + n], 'right'); return F[i:j], P[i:j]      # dráha míče do n snímků po čase t
    def kde(t, p): i = min(len(H) - 1, max(0, round(t) - a)); return warp(G @ np.linalg.inv(S) @ Hz[i] @ np.linalg.inv(H[i]) @ S, p)      # bod dráhy (srovnané podle zdi) na metry na písku
    def box(k, t):
        w = [q for q in range(max(a, int(t) - 30), min(a + len(H), int(t) + 31)) if k in PL.get(q, {})]
        mx = np.median([PL[q][k][1][0] for q in w]) if w else 0              # skok do strany = rámeček na chvíli patřil jinému hráči
        f = [q for q in w if abs(q - t) <= 15 and abs(PL[q][k][1][0] - mx) < 1.5]
        if not f: return None
        q = min(f, key=lambda q: abs(q - t)); b, g = PL[q][k]; T = H[q - a]
        return warp(T, (b[0] + b[2] / 2, b[1])) / SC, warp(T, (b[0] + b[2] / 2, b[1] + b[3])) / SC, g
    def horem(k, t, p):
        """Úder nad hlavou: míč je výš nad nohama než běžná výška hráče (rámeček sám nestačí, zahrnuje i zvednuté ruce)."""
        b = box(k, t); h = [PL[q][k][0][3] for q in range(int(t) - 60, int(t) + 61) if k in PL.get(q, {})]
        return None if b is None else bool((b[1][1] - p[1]) * SC / np.median(h) > 1)
    # uzly: začátek prvního letu, zlomy mezi lety, konec posledního letu; mezera > 25 snímků = nová část
    N = []
    for n, l in enumerate(L):
        q = L[n-1] if n else None
        if q and l['a'] - q['b'] <= 25: N.append(dict(t=(q['b'] + l['a']) / 2, p=(q['p1'] + l['p0']) / 2, i=q, o=l))
        else:
            if q: N.append(dict(t=q['b'], p=q['p1'], i=q, o=None))
            N.append(dict(t=l['a'], p=l['p0'], i=None, o=l))
    if L: N.append(dict(t=L[-1]['b'], p=L[-1]['p1'], i=L[-1], o=None))
    def cost(nd):
        E = {}
        lety = [(fl, key) for fl, key in ((nd['i'], 'g1'), (nd['o'], 'g0')) if fl and (key == 'g1' or fl[key] < gexp(0))]      # po úderu rychleji než kdekoli na kurtu = útok letí ke kameře a hloubku úderu neprozradí
        for k in IDS + ('zem',):
            e = 0
            if k == 'zem': y = kde(nd['t'], nd['p'])[1]; e = 1.0 if nd['i'] and -4 < y < 20 else 99
            else:
                b = box(k, nd['t'])
                if b is None:                                          # zakrytý hráč: ruce nevidíme, hloubku bereme z poslední známé polohy
                    f = [q for q in range(int(nd['t']) - 59, int(nd['t']) + 61) if k in PL.get(q, {}) and abs(q - nd['t']) < 60]
                    if not f: E[k] = 6.; continue
                    g = PL[min(f, key=lambda q: abs(q - nd['t']))][k][1]; e = 1.0; y = g[1]
                    for fl, key in lety: e += 1.5 * min(2, abs(np.log(fl[key] / gexp(y))))
                    E[k] = e; continue
                top, foot, g = b; h = foot[1] - top[1]; y = g[1]
                dx, dy = nd['p'][0] - top[0], nd['p'][1] - top[1]          # ruce: od půl výšky nad hlavou po pás
                e = 3 * max(0, abs(dx) / h - .25) + 3 * max(0, -dy / h - .45, dy / h - .45)
            for fl, key in lety: e += 1.5 * min(2, abs(np.log(fl[key] / gexp(y))))
            E[k] = e
        return E
    # nejlevnější posloupnost; stav = (hráč, kolikátý dotek strany) nebo dopad 'zem'
    ST = [(k, c) for k in IDS for c in (1, 2, 3, 4)] + [('zem', 0)]
    def step(s, r):
        if s[0] == 'zem': return 0 if r[0] != 'zem' else 9              # po dopadu může přijít cokoli
        if r[0] == 'zem': return 0
        if s[0] == r[0]: return 9                                       # nikdo dvakrát po sobě
        if s[0][0] == r[0][0]: return (CTYRI if r[1] == 4 else 0) if r[1] == s[1] + 1 else 9
        return PRES[s[1]] if r[1] == 1 else 9
    TR = np.array([[step(s, r) for r in ST] for s in ST], float); FREE = np.array([[0 if r[1] <= 1 else 9 for r in ST]] * len(ST), float)
    C = np.array([[nd['E'][k] for k, _ in ST] for nd in N if not nd.update(E=cost(nd))]); n = len(N)
    SV = np.array([[TR[a, b] if 'zem' in (s[0], r[0]) else (0 if r[1] == 3 else 9) if s[0] == r[0] else 0 if r[1] == 1 and s[0][0] != r[0][0] else TR[a, b] for b, r in enumerate(ST)] for a, s in enumerate(ST)])
    T = [FREE if nd['i'] is None else SV if t and N[t-1]['i'] is None else TR for t, nd in enumerate(N)]      # po nadhozu podává tentýž hráč a míč pak musí přes síť (stav 3)
    T = [np.minimum(m, 1.) if nd['o'] is None else m for m, nd in zip(T, N)]          # ztracený míč není doložený dotek, pravidla ho nevynucují
    fw, bw = C.copy(), np.zeros_like(C); fw[0] += FREE[0]
    for t in range(1, n): fw[t] += (fw[t-1][:, None] + T[t]).min(0)
    for t in range(n - 2, -1, -1): bw[t] = (T[t+1] + C[t+1] + bw[t+1]).min(1)
    M = fw + bw; path = [int(np.argmin(fw[-1]))]
    for t in range(n - 1, 0, -1): path.append(int(np.argmin(fw[t-1] + T[t][:, path[-1]])))
    ev = []
    for t, (nd, j) in enumerate(zip(N, path[::-1])):
        k, c = ST[j]; second = min(M[t][u] for u, q in enumerate(ST) if q[0] != k)       # nejlepší posloupnost s někým jiným
        jist = round(float(1 / (1 + np.exp(M[t][j] - second))), 2)
        za = None
        if nd['o'] is None and k != 'zem':                                  # míč po letu zmizel, dotek není doložený
            za = za_carou([kde(f, p) for f, p in zip(*po(nd['t'], 10))])
            if za is None and k in IDS and not any(0 < m['t'] - nd['t'] <= 40 for m in N): za = lezi([kde(f, p) for f, p in zip(*po(nd['t'], 40))], k)
            k = 'ztracen' if za is None else 'zem'
        misto = None if k == 'ztracen' else za if za is not None else kde(*(dolet(*po(nd['t'], MAXL), nd['t'], nd['p'], nd['i']['v1'][1]) if nd['o'] is None else (nd['t'], nd['p']))) if k == 'zem' else (box(k, nd['t']) or (0, 0, None))[2]      # nevidět hráče = místo neznámé
        ev.append(dict(snimek=round(nd['t']), kdo=k, poradi=c, jistota=jist, novy=nd['i'] is None, misto=misto if misto is None else [round(float(q), 1) for q in misto], horem=horem(k, nd['t'], nd['p']) if k in IDS else None))
    for q, e in zip(ev, ev[1:]):
        if q['novy'] and q['kdo'] == e['kdo'] and e['kdo'] in IDS: q['kdo'] = 'nadhoz'; e['novy'] = True; e['poradi'] = 1
    return ev, L

def rallies(ev, start=0): return vitezove(useky(ev, start))

def useky(ev, start=0):
    """Výměny od podání po dopad nebo ztrátu míče. Bod je zatím jen z místa dopadu."""
    parts, R = [], []
    for e in ev:
        q = parts[-1][-1] if parts else None
        if q is None or (e['novy'] and q['kdo'] != 'nadhoz') or q['kdo'] in ('zem', 'ztracen'): parts.append([])
        parts[-1].append(e)
    def podani(p):
        """'jiste' = nadhoz nebo další dotek a hráč u koncové čáry, 'mozne' = podávajícího není vidět, ale míč šel přes síť."""
        D = [e for e in p if e['kdo'] in IDS]
        if not D or not D[0]['novy']: return None
        k, m = D[0]['kdo'], D[0]['misto']
        if m is None: return 'mozne' if len(D) > 1 and D[1]['kdo'][0] != k[0] else None
        return 'jiste' if (m[1] < .5 if k[0] == 'A' else m[1] > 14.5) and (p[0]['kdo'] == 'nadhoz' or len(D) > 1) else None
    J = []
    for p in parts:                                                        # míč na chvíli ztracený uprostřed výměny: pokračuje do 2 s
        q = J[-1] if J else None
        if q and q[-1]['kdo'] == 'ztracen' and p[0]['snimek'] - q[-1]['snimek'] <= 60 and podani(p) != 'jiste' and (podani(q) or podani(q + p)): J[-1] = q + p
        else: J.append(p)
    for p in J:
        D = [e for e in p if e['kdo'] in IDS]; s = podani(p); zac = bool(D) and len(D) > 1 and p[0]['snimek'] - start <= 30
        D = [e for i, e in enumerate(D) if not i or e['snimek'] - D[i-1]['snimek'] >= 15]      # do 0,5 s po doteku jde o odraz od sítě
        if not s and not zac: continue                                     # přihrávka míče mimo hru
        z = p[-1]; r = dict(zacatek=D[0]['snimek'], konec=z['snimek'], podani=D[0]['kdo'] if s else None, podani_jiste=s == 'jiste', doteku=len(D), posledni=D[-1]['kdo'], doteky=[dict(snimek=e['snimek'], kdo=e['kdo'], horem=e.get('horem')) for e in D], dopad=z['misto'] if z['kdo'] == 'zem' else None, bod=None, jistota=0., duvod='míč se ztratil, dopad není vidět')
        if z['kdo'] == 'zem':
            gx, gy = z['misto']; m = min(gx, 8 - gx, gy, 16 - gy)            # vzdálenost od nejbližší čáry, záporná = aut
            lose = ('A' if gy < 8 else 'B') if m >= 0 else D[-1]['kdo'][0]
            r.update(bod='B' if lose == 'A' else 'A', duvod=f'dopad {"v kurtu" if m >= 0 else "v autu"}, {abs(m):.1f} m od čáry',
                     jistota=round(min(z['jistota'], D[-1]['jistota'], .5 + min(abs(m), 1) / 2), 2))
        r['bod_dopad'] = r['bod']; R.append(r)
    return R

def vitezove(R, strany=(), konce=()):
    """Doplní vítěze podle dalšího podání. strany = snímky, kdy si týmy vyměnily strany; A a B jsou vždy půlky hřiště v době výměny.
    konce = snímky konců setů: nový set začíná podáním, které o vítězi předchozí výměny nic neříká."""
    # kdo vyhraje, podává: jisté podání hned další výměny do 30 s určí vítěze; možné podání, které tomu odporuje, nebyla výměna
    O = []
    for r in map(dict, R[::-1]):
        n = O[-1] if O else None
        if n and n['podani_jiste'] and n['zacatek'] - r['konec'] <= 900 and not any(r['konec'] < s <= n['zacatek'] for s in konce):
            w = n['podani'][0]
            if sum(r['konec'] < s <= n['zacatek'] for s in strany) % 2: w = 'AB'[w == 'A']      # podávající mezitím přešel na druhou půlku
            ok = r['bod'] == w
            if r['podani'] and not r['podani_jiste'] and r['bod'] and not ok: continue
            r['duvod'] += f"; dál podává {'tým z ' if w != n['podani'][0] else ''}{w}" + ('' if ok or r['bod'] is None else ', ROZPOR')
            r['jistota'] = max(r['jistota'], .95) if ok else .85 if r['bod'] is None else .6; r['bod'] = w
        O.append(r)
    return O[::-1]

def vysledek(motion, ball, players):
    ev, _ = analyze(motion, ball, players); U = useky(ev, int(pohyb(motion)['start'])); return dict(udalosti=ev, vymeny=vitezove(U), surove=U)

if __name__ == '__main__':
    d = vysledek(*sys.argv[1:4]); json.dump(d, open(sys.argv[4], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for e in d['udalosti']: print(e)
    for r in d['vymeny']: print('výměna', r)
