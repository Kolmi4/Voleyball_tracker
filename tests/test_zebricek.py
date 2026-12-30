"""Ukládání žebříčku: co se smí zapsat a co server odmítne. Rating a generátor testuje test_zebricek.mjs. Spuštění: python tests/test_zebricek.py"""
import json, os, sys, tempfile, threading, urllib.error, urllib.request
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', *x) for x in (('web',), ())]
from server import Server, Stranka
from zebricek import PRAZDNO, Chyba, Stare, zmen

DEN = '2026-12-01'
def u(D, co, **J): return zmen(D, co, dict(verze=D['verze'], **J))
def nejde(D, co, veta, **J):
    try: u(D, co, **J)
    except Chyba as e: assert veta in str(e), e
    else: assert False, (co, J)
def parta(n=5):
    D = PRAZDNO
    for i in range(n): D = u(D, 'hrac', jmeno=f'Hráč {i + 1}', aktivni=True, vyhry=i, prohry=0)
    return D
Z1, Z2 = dict(a=[1, 2], b=[3, 4], sedi=[5]), dict(a=[1, 3], b=[2, 5], sedi=[4])
def hraje(): return u(parta(), 'den', datum=DEN, pritomni=[1, 2, 3, 4, 5], blok=[Z1, Z2])

def test_hraci():
    D = parta(); assert [h['id'] for h in D['hraci']] == [1, 2, 3, 4, 5] and PRAZDNO['hraci'] == []
    D = u(D, 'hrac', id=2, jmeno='  Jana  Nová ', aktivni=False, vyhry=3, prohry=4); assert D['hraci'][1] == dict(id=2, jmeno='Jana Nová', aktivni=False, vyhry=3, prohry=4)
    nejde(D, 'hrac', 'už v seznamu', jmeno='jana nová', aktivni=True, vyhry=0, prohry=0); nejde(D, 'hrac', 'jméno', jmeno=' ', aktivni=True, vyhry=0, prohry=0)
    for v in (-1, 1.5, '3', None, True): nejde(D, 'hrac', 'celá čísla', jmeno='X', aktivni=True, vyhry=v, prohry=0)
    nejde(D, 'hrac', 'není', id=99, jmeno='X', aktivni=True, vyhry=0, prohry=0)

def test_zapis_zapasu():
    D = u(hraje(), 'zapas', den=DEN, **Z1, skoreA=21, skoreB=17, zdroj='manual')
    assert D['zapasy'] == [dict(id=1, den=DEN, poradi=1, **Z1, skoreA=21, skoreB=17, zdroj='manual')] and D['dny'][0]['blok'] == [Z2]
    D = u(D, 'zapas', den=DEN, a=[4, 5], b=[1, 2], sedi=[3], skoreA=5, skoreB=21, zdroj='video'); assert D['zapasy'][1]['poradi'] == 2 and D['dny'][0]['blok'] == [Z2]      # zápas z videa nebyl na řadě, blok zůstane
    D = u(D, 'den', datum=DEN, pritomni=[1, 2, 3, 4], blok=[]); assert len(D['zapasy']) == 2 and len(D['dny']) == 1      # odchod hráče odehrané zápasy nechá

def test_remiza_a_neplatne_skore():
    D = hraje()
    for A, B, veta in ((21, 21, 'Remíza'), (0, 0, 'Remíza'), (-1, 21, 'celé číslo'), (21, 100, 'celé číslo'), (21, None, 'celé číslo'), ('21', 5, 'celé číslo'), (20.5, 5, 'celé číslo')): nejde(D, 'zapas', veta, den=DEN, **Z1, skoreA=A, skoreB=B, zdroj='manual')
    D = u(D, 'zapas', den=DEN, **Z1, skoreA=21, skoreB=17, zdroj='manual'); nejde(D, 'zapas', 'Remíza', id=1, **Z1, skoreA=17, skoreB=17)
    assert D['zapasy'][0]['skoreB'] == 17

def test_sestava():
    D = hraje()
    for s in (dict(a=[1, 1], b=[3, 4], sedi=[]), dict(a=[1, 2], b=[2, 4], sedi=[]), dict(a=[1], b=[3, 4], sedi=[]), dict(a=[1, 2], b=[3, 9], sedi=[]), dict(a=[1, 2], b=[3, 4], sedi=[1])): nejde(D, 'zapas', 'čtyři různí', den=DEN, **s, skoreA=21, skoreB=1, zdroj='manual')
    nejde(D, 'zapas', 'kdo hraje', den='2026-12-02', **Z1, skoreA=21, skoreB=1, zdroj='manual'); nejde(D, 'zapas', 'zdroj', den=DEN, **Z1, skoreA=21, skoreB=1, zdroj='x')

def test_uprava_a_smazani():
    D = hraje()
    for z in (Z1, Z2): D = u(D, 'zapas', den=DEN, **z, skoreA=21, skoreB=17, zdroj='manual')
    D = u(D, 'zapas', id=1, a=[1, 3], b=[2, 4], sedi=[5], skoreA=10, skoreB=21); z = D['zapasy'][0]
    assert (z['a'], z['skoreA'], z['poradi'], z['den'], z['zdroj']) == ([1, 3], 10, 1, DEN, 'manual') and D['zapasy'][1]['a'] == [1, 3]
    D = u(D, 'smazat', id=1); assert [z['id'] for z in D['zapasy']] == [2]; nejde(D, 'zapas', 'už v seznamu není', id=1, **Z1, skoreA=21, skoreB=1)

def test_dva_telefony():
    D = hraje(); po = u(D, 'zapas', den=DEN, **Z1, skoreA=21, skoreB=17, zdroj='manual')
    try: zmen(po, 'zapas', dict(verze=D['verze'], den=DEN, **Z1, skoreA=21, skoreB=17, zdroj='manual')); assert False
    except Stare: pass

def test_server():
    with tempfile.TemporaryDirectory() as K:
        os.makedirs(os.path.join(K, 'out', 'nove')); s = Server(('127.0.0.1', 0), Stranka); s.koren, s.kam = K, K; threading.Thread(target=s.serve_forever, daemon=True).start(); A = f'http://127.0.0.1:{s.server_port}'      # localhost Windows zkouší nejdřív přes IPv6 a každý dotaz pak trvá 2 s
        def posli(co, J, puvod=A):
            try: r = urllib.request.urlopen(urllib.request.Request(f'{A}/zebricek/{co}', json.dumps(J).encode(), {'Origin': puvod})); return r.status, json.load(r)
            except urllib.error.HTTPError as e: return e.code, e.read().decode()
        try:
            h = urllib.request.urlopen(A + '/zebricek').read().decode(); assert '/*DATA' not in h and b'export function spocti' in urllib.request.urlopen(A + '/zebricek.js').read()
            for i in range(4): assert posli('hrac', dict(verze=i, jmeno=f'Žaneta {i}', aktivni=True, vyhry=0, prohry=0))[0] == 200
            z = dict(den=DEN, a=[1, 2], b=[3, 4], sedi=[], zdroj='manual'); assert posli('den', dict(verze=4, datum=DEN, pritomni=[1, 2, 3, 4], blok=[]))[0] == 200
            kod, t = posli('zapas', dict(verze=5, **z, skoreA=20, skoreB=20)); assert kod == 400 and 'Remíza' in t
            assert posli('zapas', dict(verze=5, **z, skoreA=21, skoreB=12))[0] == 200 and posli('zapas', dict(verze=5, **z, skoreA=21, skoreB=12))[0] == 409
            assert posli('zapas', {})[0] == 400 and posli('smazat', dict(verze=6, id=1), 'http://jinde.cz')[0] == 403 and posli('nic', {})[0] == 404
            D = json.load(urllib.request.urlopen(A + '/zebricek/data')); assert D['verze'] == 6 and len(D['zapasy']) == 1 and D == json.load(open(os.path.join(K, 'out', 'zebricek.json'), encoding='utf-8'))
        finally: s.shutdown(); s.server_close()

if __name__ == '__main__':
    for n, t in list(globals().items()):
        if n.startswith('test_'): t(); print('OK', n)
