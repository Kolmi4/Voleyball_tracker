"""Neobvyklé vstupy z revize kódu. Spuštění: python tests/test_vstupy.py"""
import cv2, os, pickle, subprocess, sys, tempfile
K = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'); sys.path[:0] = [K, os.path.join(K, 'calibration'), os.path.join(K, 'tracking')]
sys.argv = sys.argv[:1]
import numpy as np
from evaluate_udalosti import paruj
from udalosti import dolet, flights, lezi, segments, za_carou
from skoky import najdi
from players import G, bez_casti
from zaber import ZABERY, nacti, z_rohu
from zpracuj import Chyba, krok, po_kusech
from prubezne import DOPAD, KLID, hotove, otevri, pis, zaznamy
import ball_motion, io, identita, motion, players, prubezne, yolox

def test_kratka_draha():
    for n in range(5): assert segments(np.arange(n), np.zeros((n, 2))) == []
    t = np.arange(20.); F = np.r_[np.arange(20), 500, 501]; P = np.r_[np.stack([t * 3, .5 * t * t], 1), [[0, 0], [1, 1]]]      # dva osamocené body na konci
    s = segments(F, P); assert [(a, b) for a, b, _ in s] == [(0, 19)]

def test_parovani():
    T, E = [(100, 'A1'), (110, 'B1')], [(95, 'A1', 1), (104, 'B1', 1)]
    hit, free = paruj(T, E); assert [(h[0], h[2]) for h in hit] == [(100, 95), (110, 104)] and free == []
    hit, free = paruj([(100, 'A1')], [(96, 'A2', 1), (101, 'A1', 1), (300, 'B1', 1)]); assert hit[0][2] == 101 and [e[0] for e in free] == [96, 300]

def test_neregistrovany_snimek():
    a, b = np.eye(3), 2 * np.eye(3); H, ch = motion.dopln([None, a, None, None, b]); assert ch == [0, 2, 3] and [h[0, 0] for h in H] == [1, 1, 1, 2, 2]

def test_pohyb_kamery():
    g = cv2.GaussianBlur(np.random.default_rng(0).integers(0, 256, (720, 1280), np.uint8), (0, 0), 3); g = cv2.normalize(g, None, 0, 255, cv2.NORM_MINMAX); posun = lambda dx, dy: cv2.warpAffine(g, np.float32([[1, 0, dx], [0, 1, dy]]), (1280, 720), borderMode=cv2.BORDER_REFLECT)
    jpg = lambda im: cv2.imencode('.jpg', im)[1].tobytes(); motion.init(jpg(g)); r = motion.blok([jpg(posun(3, 2)), jpg(posun(9, -4)), jpg(np.zeros_like(g)), jpg(posun(-20, 10))])      # černý snímek uprostřed: nejde srovnat a další se chytí znovu
    assert [q is None for q, _ in r] == [False, False, True, False]
    for (dx, dy), (H, _) in zip(((3, 2), (9, -4), (-20, 10)), (r[0], r[1], r[3])):
        for h in H: assert np.abs(cv2.perspectiveTransform(np.float64([[[300, 200], [900, 600]]]), h)[0] - [[300 - dx, 200 - dy], [900 - dx, 600 - dy]]).max() < .5

def test_utok_ke_kamere():
    x = np.array([[662, 301], [656, 307], [649, 312], [640, 320], [632, 329], [623, 340], [612, 354], [601, 371], [588, 389], [573, 412], [556, 440], [537, 473], [514, 515], [486, 569], [452, 633.]])      # skutečný útok do autu, IMG_8861 1733-1747
    C = np.zeros((20, 2, 3)); C[:, 0] = (100, 100, 5); C[:, 1, 2] = -50; C[:15, 1] = np.c_[x, np.full(15, 45)]; ball_motion.SC = 1.0
    T, keep = ball_motion.track(C); assert keep[:15].all() and np.allclose(T[:15, :2], x)

def test_nehybny_bod_neni_let():
    g = np.random.default_rng(3).normal(0, .8, (8, 2)); t = np.arange(20.); let = np.stack([500 + 6 * t, 300 - 9 * t + .5 * t * t], 1)
    assert flights(np.arange(8), np.r_[np.tile([400., 300], (7, 1)), [[400, 344]]] + g) == []      # IMG_8860, snímky 96-104: hrana v pozadí a pak přeskok dráhy jinam
    L = flights(np.arange(40), np.r_[let, let + (400, 200)]); assert [(l['a'], l['b']) for l in L] == [(0, 19), (20, 39)]      # přes přeskok o stovky bodů let nepokračuje

def test_dopad_prudkeho_utoku():
    P = np.array([[597, 406], [580, 432], [563, 468], [540, 509], [516, 560], [485, 622], [540, 471.]]); F = np.array([1742, 1743, 1744, 1745, 1746, 1747, 1762])      # skutečný útok do autu, IMG_8861
    assert dolet(F, P, 1744, P[2], 30)[0] == 1747 and dolet(F[:3], P[:3], 1744, P[2], 30)[0] == 1744 and dolet(F, P, 1747, P[5], 60)[0] == 1747

def test_mic_zustal_lezet():
    assert np.allclose(lezi([(1.1, 4.7)] * 30, 'A1'), (1.1, 4.7)) and lezi([(1.1, 4.7)] * 30, 'B1') is None and lezi([(1.1, 4.7)] * 20, 'A1') is None and lezi([], 'A1') is None

def test_kandidati_po_kusech():
    g = np.random.default_rng(5); pozadi = cv2.GaussianBlur(g.integers(0, 256, (720, 1280, 3), np.uint8), (0, 0), 4); I = []
    for i in range(120): im = pozadi.copy(); cv2.circle(im, (420 + 4 * i, 300), 6, (255, 255, 255), -1); I.append(cv2.imencode('.png', im)[1].tobytes())
    ball_motion.SC = 1.; H = [np.eye(3)] * 120; O = ball_motion.OKOLI; vse = np.array(ball_motion.kandidati(I, H, 0, 120)); b = 56      # stejná místa vyjdou z celého videa i po kusech
    kusy = ball_motion.kandidati(I[:b + O], H[:b + O], 0, b) + ball_motion.kandidati([None] * 2 * O + I[b + O:], H[b - O:], O, 120 - b + O, 2 * O); assert np.array_equal(vse, np.array(kusy))      # společné snímky se podruhé nečtou
    assert np.abs(vse[:, 0, :2] - [[420 + 4 * i, 300] for i in range(120)]).max() < 3

def test_filtry_mice():
    D = np.random.default_rng(6).random((97, 130), np.float32) * 60; a = np.max([cv2.filter2D(D, -1, j) for j in ball_motion.jadra(.75)], 0); assert np.abs(a - ball_motion.nejlepsi(D, .75)).max() < 1e-4
    x = np.array([-5, -3, -2, -1, 1]); y = np.array([3., 1, 4, 1, 5])
    for n, st in ((4, 1), (5, 2)): assert abs(ball_motion.vahy(tuple(x[:n].tolist())) @ y[:n] - np.polyval(np.polyfit(x[:n], y[:n], st), 0)) < 1e-9

def test_vyrez_mice():
    T = [(0, 0, 600), (0, 120, 600)]; assert yolox.vyrez_mice((450, 150), T, 1.5) == T[:1] and yolox.vyrez_mice((450, 900), T, 1.5) == T[1:] and yolox.vyrez_mice((450, 1070), T, 1.5) == T and yolox.vyrez_mice(None, T, 1.5) == T

def test_osoby_mezi_detekcemi():
    H = np.array([[[1, 0, -2 * i], [0, 1, 0], [0, 0, 1.]] for i in range(8)]); D, X = {}, {}                    # kamera ujíždí o 2 body za snímek
    for i in (0, 3, 6): D[i] = [(0, 100 + 2 * i, 50, 20, 60, .9)]; X[i] = {D[i][0][1:]: i}
    players.dopln_osoby(D, X, H, 3, 0, 8); assert sorted(D) == list(range(8)) and all(abs(D[i][0][1] - 100 - 2 * i) < 1e-6 for i in range(8)) and [X[i][D[i][0][1:]] for i in range(8)] == [0, 0, 3, 3, 3, 6, 6, 6]

def test_median():
    I = np.random.default_rng(1).integers(0, 256, (10, 6, 7, 3), np.uint8)
    for n in (5, 6, 9, 10): assert np.array_equal(ball_motion.median(I[:n]), np.median(I[:n], axis=0))

def test_za_carou():
    assert za_carou([(3, .5), (2.6, -.1), (2, -.5)]) == (2.6, -.1) and za_carou([(2.6, -.02)]) == (2.6, -.1) and za_carou([(1.3, -27), (3, 2)]) is None and za_carou([]) is None

def test_chybejici_snimek():
    try: nacti(os.path.join(tempfile.gettempdir(), 'neni_00001.jpg')); assert False
    except FileNotFoundError as e: assert 'neni_00001.jpg' in str(e)

def test_dva_ramecky_v_jednom_snimku():
    import cv2
    x, y = cv2.perspectiveTransform(np.float64([[[4, 4]]]), np.linalg.inv(G))[0, 0]; r = (0, x - 40, y - 30, 80, 30, .9); PL = {f: {'A1': ((0, 0, 0, 0), (4., 4.))} for f in range(6)}
    ležel = lambda n, k: najdi(np.array([np.eye(3)] * 6), 0, 1, {f: [r] * k if f < n else [] for f in range(6)}, PL)
    assert ležel(2, 2) == [] and [s['kdo'] for s in ležel(4, 1)] == ['A1']      # 2 snímky po 2 rámečcích nejsou 4 snímky

def test_divak_neni_schovany_hrac():
    im = lambda x, y: cv2.perspectiveTransform(np.float64([[[x, y]]]), np.linalg.inv(G))[0, 0]
    def osoba(x, y, v=120): p = im(x, y); return (0, p[0] - 20, p[1] - v, 40, v, .9)
    A1, A2, B2, divak = osoba(2, 3), osoba(6, 3), osoba(6, 12, 60), osoba(-1.3, 10, 60); D = {f: [A1, A2, B2, divak] + ([osoba(2, 12, 60)] if f < 10 or f >= 40 else []) for f in range(50)}
    with tempfile.TemporaryDirectory() as d:
        np.savez(d + '/m.npz', H=np.array([np.eye(3)] * 50), start=0, scale=1.); pickle.dump(D, open(d + '/y.pkl', 'wb')); R = players.run(d + '/m.npz', d + '/y.pkl', os.devnull)
    assert all('B1' not in R[f] for f in range(10, 40)) and all(abs(R[f]['B1'][1][0] - 2) < .1 for f in (0, 9, 45))      # od začátku jsou hráči ti dva v kurtu a divák nikoho nenahradí

def test_kus_hrace_neni_spoluhrac():
    d = lambda *b: (None, b); cely, kus, druhy = d(672, 333, 20, 72, .34), d(671, 332, 19, 40, .49), d(600, 330, 22, 70, .6)      # IMG_8861, snímek 1682: kus má vyšší jistotu než celý hráč
    assert bez_casti([druhy, kus, cely]) == [druhy, cely]

def test_prudky_utok_ke_kamere():
    t = np.arange(30); a, b = np.stack([600 + 2 * t, 200 + .25 * t * t], 1), np.stack([658 - 8. * t[:12], 420 + 2 * t[:12] + 1.3 * t[:12] ** 2], 1)      # let k úderu a po něm zdánlivé zrychlení 2,6
    L = flights(np.arange(42), np.concatenate([a, b])); assert len(L) == 2 and L[1]['g0'] > 2.2

def test_hodnoty_z_rohu():
    for V in ZABERY.values():                                              # horní výřez musí obsáhnout vzdálenější půlku i s hráčem ve výskoku
        q = z_rohu(V['roh']); (x, y, n), spodni, cely = q['vyrezy']; vz, vp = V['roh'][3], V['roh'][2]
        assert x < vz[0] - 40 and x + n > vp[0] + 40 and y < vz[1] - 70 and y + n > vz[1] + 60 and spodni[1] + spodni[2] > V['roh'][0][1] and cely == (0, 0, 0) and all(abs(a - b) < 75 for a, b in zip(q['hraci'], V['hraci']))

def test_snimky_po_kusech():
    J = np.random.default_rng(2).integers(0, 256, (7, 6, 6), np.uint8); d = io.BytesIO(J.tobytes()); K = list(po_kusech(d.read, 4, 6, 3))
    assert [len(k) for k in K] == [3, 3, 1] and np.array_equal(np.array(sum(K, [])), J) and nacti(J[0]).shape == (4, 6, 3) and np.array_equal(nacti(J[0], 0), J[0][:4])
    try: list(po_kusech(io.BytesIO(J.tobytes()[:-5]).read, 4, 6, 3)); assert False      # useknutý soubor
    except Chyba: pass

def test_navazani_vypoctu():
    with tempfile.TemporaryDirectory() as d:
        c = d + '/p.pkl'; f, Z = otevri(c, 'zápas'); assert Z == []; pis(f, [1]); pis(f, [2]); f.close(); cely = os.path.getsize(c); pis(f := open(c, 'ab'), [3] * 99); f.close()
        with open(c, 'r+b') as f: f.truncate(cely + 20)                    # výpočet skončil uprostřed zápisu
        with open(c, 'rb') as g:
            assert list(zaznamy(g)) == ['zápas', [1], [2]]; f, Z = otevri(c, 'zápas'); assert Z == [[1], [2]]; pis(f, [4]); f.close(); assert list(zaznamy(g)) == [[4]]      # čtení vedle zápisu pokračuje za tím, co už přečetlo
        f, Z = otevri(c, 'zápas'); f.close(); assert Z == [[1], [2], [4]]; f, Z = otevri(c, 'jiné rohy'); f.close(); assert Z == [] and otevri(c, 'zápas')[0].close() is None

def test_rozehrana_vymena():
    a, b, c = (dict(zacatek=z, konec=z + 100, bod=None, dopad=None) for z in (0, 300, 600)); d = dict(surove=[a, b, c], vymeny=[a, b | dict(bod='A'), c])
    q = hotove(d, 700 + KLID - 1); assert q['vymeny'] == d['vymeny'][:2] and q['surove'] == [a, b | dict(bod='A')]      # třetí ještě běží, ale její podání už určilo vítěze druhé
    s = [c | dict(dopad=[4., 2.])]; s = dict(surove=s, vymeny=s); assert hotove(s, 700 + DOPAD) == s and hotove(s, 700 + DOPAD - 1)['vymeny'] == []      # po dopadu se čeká míň
    assert hotove(d, 700 + KLID) == d and hotove(dict(surove=[], vymeny=[]), 9) == dict(surove=[], vymeny=[]) and hotove(dict(surove=[c], vymeny=[c]), 700) == dict(surove=[], vymeny=[])

def test_doplneni_vymen():
    v = lambda z, bod=None: dict(zacatek=z, konec=z + 100, bod=bod); u = lambda *V: dict(udalosti=[dict(snimek=r['zacatek']) for r in V], vymeny=list(V), surove=list(V)); P = prubezne.Prubeh(1.); od = []
    P.hotove = lambda R, o: od.append(o) or u(*[r for r in V if r['zacatek'] >= o])      # vyhodnocení jen od snímku o
    V = [v(0)]; assert P.dopln()['vymeny'] == V and P.dopln() is None; V = [v(0, 'A'), v(300)]; assert P.dopln()['vymeny'] == V
    V = [v(0, 'A'), v(300, 'B'), v(600)]; P.dopln(); assert P.dopln() is None and od == [0, 0, 0, 101, 401] and {k: P.cele[k] for k in u()} == u(*V)

def test_sledovani_po_castech():
    g = np.random.default_rng(4); im = lambda x, y: cv2.perspectiveTransform(np.float64([[[x, y]]]), np.linalg.inv(G))[0, 0]; H = [np.eye(3)] * 60
    D = [[(0, (p := im(x + g.normal(0, .1), y))[0] - 20, p[1] - 90, 40, 90, .9) for x, y in ((2, 3), (6, 3), (2, 12), (6, 12)) if g.random() > .1] for _ in H]; s = {}
    assert players.sleduj(H, D, 0, 1., {}) == players.sleduj(H[:25], D, 0, 1., s) | players.sleduj(H[25:], D, 25, 1., s)

def test_prohozeni_spoluhraci():
    g = np.random.default_rng(6); T = g.normal(100, 20, (2, 192)).astype(np.float32); b = ((0, 0, 10, 20), (50, 0, 10, 20)); R, X = {}, {}      # dva stojící hráči, mezi snímky 80 a 140 mají prohozená označení
    for f in range(200): kdo = {k: i ^ (80 <= f < 140) for i, k in enumerate(('A1', 'A2')) if g.random() > .1}; R[f] = {k: (b[i], (0, 0)) for k, i in kdo.items()}; X[f] = {k: T[i] + g.normal(0, 10, 192).astype(np.float32) for k, i in kdo.items()}
    O, _ = identita.oprav(R, X); assert all((O[f] != R[f]) == (80 <= f < 140) for f in R if R[f])

def test_snimkova_frekvence():
    assert [krok(f) for f in (29.97, 29.988, 30, 59.94, 60, 119.9)] == [1, 1, 1, 2, 2, 4]
    for f in (0, 24, 25, 50):
        try: krok(f); assert False, f
        except Chyba as e: assert f'{f} snímků' in str(e)

def test_chybna_jmena():
    for j in ('A1', 'X9=Petr'):
        v = subprocess.run([sys.executable, os.path.join(K, 'statistiky.py'), 'x', 'x', 'x', '--jmena', j], capture_output=True); assert v.returncode == 2 and b'Traceback' not in v.stderr

if __name__ == '__main__':
    for n, t in list(globals().items()):
        if n.startswith('test_'): t(); print('OK', n)
