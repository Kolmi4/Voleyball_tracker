"""Ukládání žebříčku: co se smí zapsat, co server odmítne a že se bez hesla nikdo nic nedozví. Rating a generátor testuje test_zebricek.mjs. Spuštění: python tests/test_zebricek.py
Se ZKUSEBNI_DATABAZE=postgresql://... projde totéž i proti skutečnému Postgresu. Musí být prázdný, na ostrou databázi to nepouštějte."""
import contextlib, http.client, io, json, os, sys, tempfile, threading
from http.server import ThreadingHTTPServer
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', *x) for x in (('src', 'web'), ('src',), ('api',))]
import index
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

HESLO, ZEBRICEK, DATA = 'tajne-heslo-party-1', '/zebricek', '/zebricek/data'

@contextlib.contextmanager
def bezi(S, H, **k):
    """Spustí server a dá funkci dotaz(metoda, adresa, tělo, hlavičky) -> (kód, text, hlavičky). Adresa je číslem, localhost Windows zkouší nejdřív přes IPv6 a každý dotaz pak trvá 2 s."""
    s = S(('127.0.0.1', 0), H); [setattr(s, *x) for x in k.items()]; threading.Thread(target=s.serve_forever, daemon=True).start(); A = f'127.0.0.1:{s.server_port}'
    def dotaz(metoda, adresa, J=None, **h):
        c = http.client.HTTPConnection(A, timeout=30); c.request(metoda, adresa, None if J is None else J if isinstance(J, bytes) else json.dumps(J).encode(), {'Origin': f'http://{A}'} | h); r = c.getresponse(); t = r.read().decode(); c.close(); return r.status, t, r.headers
    try: yield dotaz
    finally: s.shutdown(); s.server_close()

def internet(uloziste, heslo=HESLO): return bezi(ThreadingHTTPServer, type('H', (index.handler,), dict(uloziste=uloziste, heslo=heslo, log_message=lambda *a: None)))
def vstup(dotaz, heslo=HESLO):
    kod, _, h = dotaz('POST', '/zebricek/vstup', dict(heslo=heslo)); return kod, {'Cookie': h.get('Set-Cookie', '').split(';')[0]}
def uloziste():
    yield index.Pamet()
    if os.environ.get('ZKUSEBNI_DATABAZE'): yield index.Databaze(os.environ['ZKUSEBNI_DATABAZE'])

def test_ukladani():
    for U in uloziste():
        with internet(U) as dotaz:
            kod, S = vstup(dotaz); assert kod == 204
            posli = lambda co, J: dotaz('POST', f'/zebricek/{co}', J, **S)
            assert json.loads(dotaz('GET', DATA, **S)[1]) == PRAZDNO
            for i in range(4): assert posli('hrac', dict(verze=i, jmeno=f'Žaneta {i} </script>', aktivni=True, vyhry=0, prohry=0))[0] == 200
            z = dict(den=DEN, a=[1, 2], b=[3, 4], sedi=[], zdroj='manual'); assert posli('den', dict(verze=4, datum=DEN, pritomni=[1, 2, 3, 4], blok=[]))[0] == 200
            kod, t, _ = posli('zapas', dict(verze=5, **z, skoreA=20, skoreB=20)); assert kod == 400 and 'Remíza' in t
            kod, t, _ = posli('zapas', dict(verze=5, **z | dict(b=[2, 4]), skoreA=21, skoreB=20)); assert kod == 400 and 'čtyři různí' in t
            assert posli('zapas', dict(verze=5, **z, skoreA=21, skoreB=12))[0] == 200
            kod, t, _ = posli('zapas', dict(verze=5, **z, skoreA=21, skoreB=12)); assert kod == 409 and 'někdo jiný' in t
            for J in ({}, [], None, b'{', b'', dict(verze=6, jmeno='a\0b', aktivni=True, vyhry=0, prohry=0)): assert posli('hrac', J)[0] == (200 if isinstance(U, index.Pamet) and isinstance(J, dict) and J else 400), J      # nulový znak odmítne až Postgres
            assert posli('nic', {})[0] == 404 and dotaz('GET', '/zebricek/nic', **S)[0] == 404
            D = json.loads(dotaz('GET', DATA, **S)[1]); assert len(D['zapasy']) == 1 and D['zapasy'][0]['zdroj'] == 'manual' and D == U.nacti()
            v = D['verze']; assert dotaz('GET', f'{DATA}?verze={v}', **S)[:2] == (204, '') and json.loads(dotaz('GET', f'{DATA}?verze={v - 1}', **S)[1]) == D and dotaz('GET', f'{DATA}?verze=x', **S)[0] == 400
            kod, h, _ = dotaz('GET', ZEBRICEK, **S); assert kod == 200 and 'Žaneta 3' in h and '/*DATA' not in h and 'Žaneta 3 </script>' not in h

def test_dva_telefony_naraz():
    """Oba vyšly ze stejné verze a zapisují ve stejnou chvíli: uloží se právě jeden."""
    for U in uloziste():
        D = U.nacti() or PRAZDNO; kody, start = [], threading.Barrier(6); nove = zmen(D, 'hrac', dict(verze=D['verze'], jmeno='Souběh', aktivni=True, vyhry=0, prohry=0))
        def pis():
            start.wait()
            try: U.uloz(dict(nove)); kody.append(1)
            except Stare: kody.append(0)
        T = [threading.Thread(target=pis) for _ in range(6)]; [x.start() for x in T]; [x.join() for x in T]; assert sorted(kody) == [0] * 5 + [1], kody

def test_bez_hesla_nic():
    U = index.Pamet(); U.uloz(zmen(PRAZDNO, 'hrac', dict(verze=0, jmeno='Tajný Hráč', aktivni=True, vyhry=0, prohry=0)))
    with internet(U) as dotaz:
        dobra = vstup(dotaz)[1]['Cookie']; novy = dict(verze=1, jmeno='Vetřelec', aktivni=True, vyhry=0, prohry=0)
        for c in ('', 'x=1', '__Host-zebricek=', '__Host-zebricek=' + HESLO, dobra[:-1] + ('0' if dobra[-1] != '0' else '1'), dobra.replace('=', '=ž').encode('utf-8').decode('latin-1'), ';;="'):
            for adresa in (ZEBRICEK, DATA, DATA + '?verze=0'):
                kod, t, h = dotaz('GET', adresa, Cookie=c); assert kod == 401 and 'Tajný' not in t and not h['Set-Cookie'], (c, adresa)
            for co in ('hrac', 'den', 'zapas', 'smazat', 'nic'): assert dotaz('POST', '/zebricek/' + co, novy, Cookie=c)[0] == 401, (c, co)
        for h in ('', 'spatne', HESLO[:-1], HESLO + 'x', 'ž' * 20, None, 1): assert vstup(dotaz, h) == (403, {'Cookie': ''}), h
        for J in (b'', b'[]', b'{}', b'"x"'): kod, _, h = dotaz('POST', '/zebricek/vstup', J); assert kod == 400 and not h['Set-Cookie']
        for puvod in ('http://jinde.cz', 'null', ''): assert dotaz('POST', '/zebricek/hrac', novy, Cookie=dobra, Origin=puvod)[0] == dotaz('POST', '/zebricek/vstup', dict(heslo=HESLO), Origin=puvod)[0] == 403      # cizí web nesmí zapsat ani přes přihlášený telefon
        assert U.nacti()['verze'] == 1 and dotaz('GET', ZEBRICEK, Cookie=dobra)[0] == 200
        kod, _, h = dotaz('POST', '/zebricek/vstup', dict(heslo=f' {HESLO} ')); assert kod == 204 and HESLO not in h['Set-Cookie'] and all(x in h['Set-Cookie'] for x in ('Secure', 'HttpOnly', 'SameSite=Lax', 'Path=/'))
        assert dotaz('GET', '/')[2]['Location'] == ZEBRICEK and 'export function spocti' in dotaz('GET', '/zebricek.js')[1] and dotaz('GET', DATA, Cookie=dobra)[2]['Cache-Control'] == 'no-store'
    with internet(U, 'uplne-jine-heslo-2') as dotaz: assert dotaz('GET', DATA, Cookie=dobra)[0] == 401      # změna hesla odhlásí všechny
    for h in ('', 'kratke'):                                               # bez nastaveného hesla je zavřeno, ne otevřeno
        with internet(U, h) as dotaz: assert dotaz('GET', ZEBRICEK)[0] == dotaz('GET', DATA, Cookie=dobra)[0] == dotaz('POST', '/zebricek/vstup', dict(heslo=h))[0] == 503

def test_vypadek_databaze():
    class Mrtva:
        def nacti(self, od=-1): raise index.Vypadek
    with internet(Mrtva()) as dotaz, contextlib.redirect_stderr(io.StringIO()): kod, t, _ = dotaz('GET', DATA, **vstup(dotaz)[1]); assert kod == 503 and 'neodpovídá' in t

def test_odkaz_z_domaciho_serveru():
    with tempfile.TemporaryDirectory() as K:
        os.makedirs(os.path.join(K, 'out', 'nove')); p = os.path.join(K, 'out', 'zebricek_adresa.txt')
        with bezi(Server, Stranka, koren=K, kam=K) as dotaz:
            assert dotaz('GET', ZEBRICEK)[0] == 404
            for a, cil in (('https://zebricek.example/zebricek\n', 'https://zebricek.example/zebricek'), ('javascript:1', None), ('https://a\nX: 1', None), ('', None)):
                open(p, 'w', encoding='utf-8').write(a); kod, _, h = dotaz('GET', ZEBRICEK); assert (kod, h['Location']) == (302 if cil else 404, cil)
            assert dotaz('POST', '/zebricek/hrac', {})[0] == dotaz('GET', DATA)[0] == 404      # doma se už nic neukládá

if __name__ == '__main__':
    for n, t in list(globals().items()):
        if n.startswith('test_'): t(); print('OK', n)
