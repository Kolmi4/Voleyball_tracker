"""Neobvyklé vstupy z revize kódu. Spuštění: python tests/test_vstupy.py"""
import cv2, os, pickle, subprocess, sys, tempfile
K = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'); sys.path[:0] = [K, os.path.join(K, 'calibration'), os.path.join(K, 'tracking')]
sys.argv = sys.argv[:1]
import numpy as np
from evaluate_udalosti import paruj
from udalosti import flights, segments, za_carou
from skoky import najdi
from players import G, bez_casti
from zaber import ZABERY, nacti, z_rohu
from zpracuj import Chyba, krok, po_kusech
import ball_motion, io, motion, players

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
    motion.R = [(np.zeros((0, 2), np.float32), np.zeros((1, 128), np.float32))]; motion.SC = 1; f = motion.feats
    motion.feats = lambda _: [(np.zeros((1, 2), np.float32), None)]
    try: H, q = motion.one(0); assert H is None and q[0] == 0
    finally: motion.feats = f

def test_utok_ke_kamere():
    x = np.array([[662, 301], [656, 307], [649, 312], [640, 320], [632, 329], [623, 340], [612, 354], [601, 371], [588, 389], [573, 412], [556, 440], [537, 473], [514, 515], [486, 569], [452, 633.]])      # skutečný útok do autu, IMG_8861 1733-1747
    C = np.zeros((20, 2, 3)); C[:, 0] = (100, 100, 5); C[:, 1, 2] = -50; C[:15, 1] = np.c_[x, np.full(15, 45)]; ball_motion.SC = 1.0
    T, keep = ball_motion.track(C); assert keep[:15].all() and np.allclose(T[:15, :2], x)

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
    J = [b'\xff\xd8' + bytes([i]) * 9 + b'\xff\xd9' for i in range(7)]; d = io.BytesIO(b''.join(J)); K = list(po_kusech(lambda _: d.read(5), 3))      # značka konce padne i na hranici čtení
    assert [len(k) for k in K] == [3, 3, 1] and sum(K, []) == J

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
