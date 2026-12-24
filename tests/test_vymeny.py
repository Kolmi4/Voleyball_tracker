"""Pravidla výměn a oprava totožnosti na umělých datech. Spuštění: python tests/test_vymeny.py"""
import os, sys
S = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'); sys.path[:0] = [S, os.path.join(S, 'tracking')]
import numpy as np
from udalosti import rallies
from identita import prohozeni

def e(f, kdo, misto=None, novy=False): return dict(snimek=f, kdo=kdo, poradi=1, jistota=.9, novy=novy, misto=misto)
def serve(f, k): m = [3, -.5 if k[0] == 'A' else 16.2]; return [e(f - 20, 'nadhoz', m, True), e(f, k, m, True)]

def test_podani_do_site():
    r, = rallies(serve(100, 'B1') + [e(130, 'zem', [3, 9.4])]); assert r['bod'] == 'A' and r['doteku'] == 1

def test_eso_a_aut():
    r, = rallies(serve(100, 'A1') + [e(150, 'zem', [3, 12])]); assert r['bod'] == 'A'
    r, = rallies(serve(100, 'A1') + [e(150, 'zem', [3, 17])]); assert r['bod'] == 'B'

def test_prihravka_mimo_hru():
    assert rallies([e(100, 'A1', [3, 3], True), e(130, 'zem', [3, 12])]) == []

def test_ztraceny_mic_pokracuje():
    r, = rallies(serve(100, 'A1') + [e(110, 'ztracen'), e(140, 'B1', [3, 12], True), e(180, 'zem', [4, 2])])
    assert r['konec'] == 180 and r['bod'] == 'B'

def test_vitez_podle_dalsiho_podani():
    a, b = rallies(serve(100, 'A1') + [e(140, 'ztracen')] + serve(400, 'B1') + [e(430, 'zem', [3, 9])]); assert a['bod'] == 'B' and a['bod_dopad'] is None
    a, b = rallies(serve(100, 'A1') + [e(150, 'zem', [3, 12])] + serve(400, 'B1') + [e(430, 'zem', [3, 9])]); assert a['bod'] == 'B' and 'ROZPOR' in a['duvod']

def test_nejista_vymena_nepreda_viteze():
    """Mezi výměnou a jistým podáním je možná výměna: když sedí, předchozí vítěz se z jistého podání nebere."""
    mozna = [e(300, 'A2', None, True), e(330, 'B1', [3, 12]), e(360, 'zem', [3, 3])]
    a, m, b = rallies(serve(100, 'B1') + [e(140, 'ztracen')] + mozna + serve(600, 'B1') + [e(630, 'zem', [3, 9])]); assert a['bod'] is None and m['bod'] == 'B'
    a, b = rallies(serve(100, 'B1') + [e(140, 'ztracen')] + mozna + serve(600, 'A1') + [e(630, 'zem', [3, 9])]); assert a['bod'] == 'A'     # odporuje, vypadne

def test_totoznost():
    g = np.random.default_rng(0); pos = lambda x: ((x, 100, 40, 100, .9), (x / 50, 3)); R, X, true = {}, {}, {}
    base = {'p': g.normal(100, 20, 192), 'q': g.normal(100, 20, 192)}
    for f in range(300):
        sw = 100 <= f < 220; who = {'A1': 'q' if sw else 'p', 'A2': 'p' if sw else 'q'}
        if 150 <= f < 180: del who['A1' if f % 2 else 'A2']               # vidět jen jeden, označení se střídá
        R[f] = {k: pos(100 if v == 'p' else 300) for k, v in who.items()}; X[f] = {k: base[v] + g.normal(0, 8, 192) for k, v in who.items()}; true[f] = int(sw)
    st, acc = prohozeni(X, R, ('A1', 'A2')); assert st == true and acc > .99

if __name__ == '__main__':
    for n, t in list(globals().items()):
        if n.startswith('test_'): t(); print('OK', n)
