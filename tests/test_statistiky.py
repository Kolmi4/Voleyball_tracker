"""Skóre, výměna stran a statistiky na umělých zápasech. Spuštění: python tests/test_statistiky.py"""
import os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
import numpy as np
from skore import Zapas, spocti
from statistiky import autor, polohy, rozbor, rychlosti, statistiky
from udalosti import vitezove

def v(t, *doteky, bod=None, dopad=None, podani=True):
    D = [dict(snimek=t + 30 * i, kdo=k[:2], horem=k.endswith('h')) for i, k in enumerate(doteky)]
    return dict(zacatek=t, konec=t + 30 * len(D), podani=D[0]['kdo'] if podani else None, podani_jiste=podani, doteky=D, doteku=len(D), posledni=D[-1]['kdo'], dopad=dopad, bod=bod, bod_dopad=bod, jistota=.9, duvod='')
def R(*a, **k): A, z, p = rozbor(v(0, *a, **k)); return sorted(x for x in A if x[1] != 'doteky'), z, p

def test_zdroje():
    assert R('A1', bod='A') == ([('A1', 'esa'), ('A1', 'podani')], 'eso', 1)
    assert R('A1', bod='B') == ([('A1', 'podani'), ('A1', 'podani_chyby')], 'chyba', 0)
    assert R('A1', 'B2', bod='A', dopad=[3, 9])[0] == sorted([('A1', 'podani'), ('B2', 'prijem'), ('B2', 'prijem_chyby'), ('A1', 'esa')])
    a, z, p = R('A1', 'B2', 'B1', 'B2h', bod='B', dopad=[3, 3]); assert z == 'utok' and p == 2 and {('B2', 'utok_body'), ('B2', 'smec_body'), ('B2', 'smec')} <= set(a)
    a, z, p = R('A1', 'B2', 'B1', 'B2', bod='B', dopad=[3, 3]); assert ('B2', 'utok_body') in a and not any('smec' in c for _, c in a)          # bagr není smeč
    a, z, p = R('A1', 'B2', 'B1', 'B2h', bod='A', dopad=[3, -1]); assert z == 'chyba' and ('B2', 'smec_chyby') in a
    a, z, p = R('A1', 'B2', 'B1', 'B2h', 'A2', bod='B', dopad=[3, 2]); assert z == 'utok' and a.count(('B2', 'utok')) == 1 and ('B2', 'smec_body') in a
    a, z, p = R('A1', 'B2', 'B1', bod='A', dopad=[3, 12]); assert z == 'chyba' and not any('utok' in c for _, c in a)                              # pokažená nahrávka
    a, z, p = R('A1', 'B2', 'B1', 'B2', 'B1', 'A2', bod='A'); assert z == 'chyba' and ('B2', 'jine_chyby') in a and not any(k == 'A2' for k, _ in a)                          # čtyři doteky

def test_autor():
    def a(*d, **k): A, z, _ = rozbor(v(0, *d, **k)); return z, *autor(A, z)
    assert a('A1', bod='A') == ('eso', 'A1', None) and a('B2', bod='A') == ('chyba', 'B2', 'podání')
    assert a('A1', 'B2', 'B1', 'B2h', bod='B', dopad=[3, 3]) == ('utok', 'B2', None) and a('A1', 'B2', 'B1', 'B2h', bod='A', dopad=[3, -1]) == ('chyba', 'B2', 'útok')
    assert a('A1', 'B2', 'B1', bod='A', dopad=[3, 12]) == ('chyba', 'B1', 'nahrávka') and a('A1', 'B2', 'B1', 'B2', 'B1', bod='A') == ('chyba', 'B2', 'třetí dotek nešel přes síť')
    assert rozbor(v(0, 'A1', 'B2', 'A2', bod='B', dopad=[6.8, 8.8]))[1:] == ('utok', 2)      # těsně za sítí a bod soupeře = síť nepřeletěl
    assert rozbor(v(0, 'A1', 'B2', 'A2', bod='B', dopad=[7.8, 12]))[1:] == ('chyba', 3)      # těsně u čáry a bod soupeře = aut
    assert all(r['zmena'] is None for r in statistiky([v(100 + 400 * i, 'A1', bod='A') for i in range(8)])['vymeny'])      # strany se nemění ani po 7 bodech

def test_skok_patri_nejblizsi_stope():
    import cv2, numpy as np; from skoky import najdi; from players import G
    def r(x): u, w = cv2.perspectiveTransform(np.float64([[[x, 4]]]), np.linalg.inv(G))[0, 0]; return (0, u - 40, w - 30, 80, 30, .9)
    PL = {f: {'A1': ((0, 0, 0, 0), (3., 4.)), 'A2': ((0, 0, 0, 0), (4.2, 4.))} for f in range(8)}      # dva ležící hráči 1,2 m od sebe
    s = najdi(np.array([np.eye(3)] * 8), 0, 1, {f: [r(3), r(4.2)] if f == 0 else [r(4.2)] for f in range(8)}, PL); assert [q['kdo'] for q in s] == ['A2']      # A1 hned vstal, dál leží jen A2

def test_celkem():
    h = statistiky([v(100, 'A1', 'B2', 'B1', bod='A', dopad=[3, 12]), v(500, 'A1', 'B2', 'B1', 'B2', 'B1', 'A2', bod='A'), v(900, 'A1', 'B2')])['hraci']
    assert [h[k]['doteky'] for k in ('A1', 'A2', 'B1', 'B2')] == [3, 0, 2, 4] and h['B1']['jine_chyby'] == h['B2']['jine_chyby'] == 1      # čtvrtý dotek ani nic po něm se nepočítá

def test_pravidla_zapasu():
    z = Zapas(); o = [z.bod(0) for _ in range(21)]; assert o[6] == o[13] == 'strany' and o[20] == 'set' and z.sety == [(21, 0)]
    z = Zapas(); [z.bod(i % 2) for i in range(40)]; assert z.bod(0) is None and z.skore == [21, 20]; z.bod(1); z.bod(1); assert z.bod(1) == 'set' and z.sety == [(21, 23)]
    z = Zapas(); [z.bod(0) for _ in range(21)]; [z.bod(1) for _ in range(21)]; o = [z.bod(0) for _ in range(15)]; assert o[4] == 'strany' and o[-1] == 'konec' and z.vyhrane() == [2, 1]

def test_cely_zapas():
    """Náhodné zápasy bez výměny stran i s ní: z podání a neúplných dopadů se musí obnovit přesné skóre přes sety."""
    for seed, strany in [(s, m) for s in range(40) for m in ((), 'auto')]:
        g = random.Random(seed); z, V, t, pod, body = Zapas(), [], 100, 0, []
        while not z.konec:
            if not strany: z.otoceno = False
            s = z.pulka(pod); w = g.random() < .5; w = int(w); pw = z.pulka(w); konci = z.ukonci(w)
            V.append(v(t, s + '1', bod=pw if konci or g.random() < .5 else None)); body.append(w); co = z.bod(w); pod = g.randrange(2) if co == 'set' else w; t += 400
        r, k = spocti(V, vitezove, strany); assert k.sety == z.sety and [q['vitez'] for q in r] == body, seed

def test_sideout_a_rucni_strany():
    V = [v(100, 'A1', bod=None), v(500, 'B1', bod=None), v(900, 'A2', bod='A')]          # mezi 2. a 3. výměnou si týmy prohodily strany
    s = statistiky(V, [800]); assert [r['vitez'] for r in s['vymeny']] == [1, 1, 1] and s['skore'] == [0, 3]
    a, b = s['tymy']; assert (a['podani_vymen'], a['breakpoint'], b['sideout'], b['breakpoint'], b['serie'], b['vedeni']) == (1, 0, 1, 2, 3, 3)
    assert s['hraci']['B2']['esa'] == 1 and s['hraci']['A2']['podani'] == 0              # po výměně stran je hráč z A2 z druhého týmu

def test_skoky():
    V = [v(100, 'A1', 'B2', 'B1', 'B2h', bod='B', dopad=[3, 3]), v(500, 'B1', 'A1', bod='B', dopad=[3, 2]), v(900, 'B1', 'A2', bod='A', dopad=[3, 12])]
    S = [dict(snimek=a, konec=a + 20, kdo=k) for a, k in ((135, 'B2'), (535, 'A1'), (590, 'A2'), (935, 'A2'), (1200, 'A1'))]
    h = statistiky(V, skoky=S)['hraci']      # B2 zachránil příjem, A1 ne, A2 jednou pozdě po výměně nedosáhl a jednou skokem vyhrál, poslední je mimo hru
    assert [(h[k]['skoky'], h[k]['skoky_ok']) for k in ('A1', 'A2', 'B1', 'B2')] == [(1, 0), (2, 1), (0, 0), (1, 1)]
    assert statistiky([v(100, 'A1', 'B2')], skoky=S[:1])['hraci']['B2']['skoky'] == 0      # neznámý konec výměny

def test_metry_jen_ve_hre():
    g = np.random.default_rng(1); PL = {f: {'A1': (None, (2 + min(max(f - 100, 0), 90) * .05 + g.normal(0, .03), 4))} for f in range(400)}
    R = [dict(zacatek=100, konec=190, otoceno=False)]; p = polohy(PL, R)['A1']; assert abs(p['m'] - 4.5) < .4 and p['snimky'] == 91

def test_rychlost():
    PL = {f: {'A1': (None, (4, 0)), 'B2': (None, (4, 12 if f < 60 else 13 if 82 <= f <= 98 else 9))} for f in range(140)}      # B2 při útoku na 90 vyskočí, ve skutečnosti stojí na 9 m
    m = lambda *d, **k: rychlosti(PL, statistiky([v(0, *d, **k)])['vymeny']); km = lambda s: round(s / 30 * 30000 / 1001 * 3.6, 1)
    h = m('A1', 'B2', 'B1', 'B2h', bod='B', dopad=[4, 2]); assert h['A1'] == dict(podani=[km(12)], utok=[]) and h['B2'] == dict(podani=[], utok=[km(7)])
    assert m('A1', 'B2', 'B1', 'B2h', bod='A', dopad=[4, -.1])['B2']['utok'] == []      # ztracen za čárou u kamery
    def z(*d, **k): V = statistiky([v(0, *d, **k)])['vymeny']; rychlosti(PL, V); return V[0]['rychlost']      # rychlost u zdroje bodu
    assert z('A1', 'B2', bod='A') == km(12) and z('A1', 'B2', 'B1', 'B2h', bod='B', dopad=[4, 2]) == km(7)
    assert z('A1', 'B2', 'B1', 'B2h', bod='A', dopad=[4, -.1]) is None and z('A1', 'B2', 'B1', bod='A', dopad=[4, 12]) is None      # neviděný dopad a chyba po cizím podání
    assert m('A1', bod='B', dopad=[4, 7])['A1']['podani'] == [] and m('A1', bod='A', dopad=[4, 14])['A1']['podani'] == [km(14)]      # do sítě ne, eso ano

if __name__ == '__main__':
    for n, t in list(globals().items()):
        if n.startswith('test_'): t(); print('OK', n)
