"""Žebříček na internetu: stránka, přihlášení a ukládání. Na Vercelu sem míří všechny adresy (vercel.json), co se smí uložit, hlídá src/web/zebricek.py.
Nastavení je v proměnných prostředí: DATABASE_URL (přidá Neon sám) a ZEBRICEK_HESLO. Bez hesla nebo s krátkým heslem server nikoho nepustí.
Zkouška na tomhle počítači, data jen v paměti: python api/index.py"""
import hashlib, hmac, json, os, sys, traceback
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src', 'web'))
from sablona import TADY, vloz
from zebricek import PRAZDNO, ZMENENO, ZMENY, Chyba, Stare, zmen

SUSENKA, NEJKRATSI = '__Host-zebricek', 16                                 # kratší heslo by šlo uhodnout zkoušením
HTML, JSON, TEXT = (t + '; charset=utf-8' for t in ('text/html', 'application/json', 'text/plain'))

class Vypadek(Exception): """Databáze neodpovídá."""

class Pamet:
    """Úložiště na zkoušku a pro testy, po vypnutí se zapomene."""
    def __init__(self): self.verze = {}
    def nacti(self, od=-1): v = max(self.verze, default=-1); return self.verze[v] if v > od else None
    def uloz(self, D):
        if self.verze.setdefault(D['verze'], D) is not D: raise Stare(ZMENENO)

class Databaze:
    """Postgres. Každé uložení je nový řádek a staré zůstávají, takže se dá ke každé verzi vrátit. Dva zápisy se stejnou verzí nepustí primární klíč."""
    def __init__(self, url): self.url, self.hotovo = url, False
    def dotaz(self, sql, *hodnoty):
        import psycopg
        try:
            with psycopg.connect(self.url, connect_timeout=10, prepare_threshold=None) as c:      # spojení jde přes pooler, ten připravené dotazy nezná
                if not self.hotovo: c.execute('create table if not exists zebricek (verze int primary key, data jsonb not null, ulozeno timestamptz not null default now())')
                r = c.execute(sql, hodnoty).fetchone()
            self.hotovo = True; return r
        except psycopg.DataError as e: raise ValueError from e              # třeba znak, který databáze neumí uložit
        except psycopg.Error as e: raise Vypadek from e
    def nacti(self, od=-1):
        r = self.dotaz('select data from zebricek where verze > %s order by verze desc limit 1', od); return r and r[0]
    def uloz(self, D):
        if not self.dotaz('insert into zebricek (verze, data) values (%s, %s) on conflict do nothing returning verze', D['verze'], json.dumps(D)): raise Stare(ZMENENO)

def propustka(heslo):
    """Co si telefon pamatuje místo hesla. Po změně hesla přestane platit všem."""
    return hmac.new(heslo.encode(), b'zebricek', hashlib.sha256).hexdigest()
def stejne(a, b): return hmac.compare_digest(a.encode('utf-8', 'replace'), b.encode())

class handler(BaseHTTPRequestHandler):                                     # jméno určuje Vercel
    uloziste, heslo = None, None
    def odpovez(self, telo, typ=TEXT, kod=200, **hlavicky):
        h = telo.encode(); self.send_response(kod)
        for k, v in {'Content-Type': typ, 'Content-Length': str(len(h)), 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "frame-ancestors 'none'", **{k.replace('_', '-'): v for k, v in hlavicky.items()}}.items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(h)
    def posli(self, D, kod=200): self.odpovez(json.dumps(D, ensure_ascii=False), JSON, kod)
    def susenka(self): return {'Set_Cookie': f'{SUSENKA}={propustka(self.heslo)}; Path=/; Max-Age=34560000; Secure; HttpOnly; SameSite=Lax'}      # 400 dní, víc prohlížeče nedovolí; každé otevření je prodlouží
    def pusten(self):
        try: s = SimpleCookie(self.headers.get('Cookie', '')).get(SUSENKA)
        except CookieError: s = None
        return bool(s) and stejne(s.value, propustka(self.heslo))
    def telo(self): return json.loads(self.rfile.read(max(0, min(int(self.headers.get('Content-Length', 0)), 100000))))
    def obsluz(self, co):
        """Společné pro čtení i zápis: nastavení, výpadek databáze a nesmysly v dotazu."""
        self.heslo = self.heslo or os.environ.get('ZEBRICEK_HESLO', '').strip()
        if len(self.heslo) < NEJKRATSI: return self.odpovez(f'Žebříček ještě není nastavený, chybí heslo aspoň o {NEJKRATSI} znacích.', kod=503)
        if handler.uloziste is None: handler.uloziste = Databaze(os.environ.get('DATABASE_URL', ''))
        try: co(urlsplit(self.path).path.strip('/').split('/'))
        except Chyba as e: self.odpovez(str(e), kod=409 if isinstance(e, Stare) else 400)
        except (ValueError, KeyError, TypeError, AttributeError): self.odpovez('Tomuhle požadavku server nerozumí.', kod=400)
        except Vypadek: traceback.print_exc(); self.odpovez('Databáze teď neodpovídá. Zkuste to za chvíli znovu.', kod=503)
    def cteni(self, c):
        if c == ['']: return self.odpovez('', kod=302, Location='/zebricek')
        if c == ['zebricek.js']: return self.odpovez(open(os.path.join(TADY, 'zebricek.js'), encoding='utf-8').read(), 'text/javascript; charset=utf-8')
        if c not in (['zebricek'], ['zebricek', 'data']): return self.odpovez('Tahle stránka tu není.', kod=404)
        if not self.pusten(): return self.odpovez(vloz('zebricek.html', None), HTML, 401) if len(c) == 1 else self.odpovez(ZAMCENO, kod=401)
        if len(c) == 1: return self.odpovez(vloz('zebricek.html', self.uloziste.nacti() or PRAZDNO), HTML, **self.susenka())
        od = int(parse_qs(urlsplit(self.path).query).get('verze', [-1])[0]); D = self.uloziste.nacti(od)      # stránka se ptá pořád dokola, beze změny se nic neposílá
        self.posli(D or PRAZDNO) if D or od < 0 else self.odpovez('', kod=204)
    def zapis(self, c):
        if not self.headers.get('Host') or urlsplit(self.headers.get('Origin', '')).netloc != self.headers['Host']: return self.odpovez('Zapisovat jde jen z téhle stránky.', kod=403)
        if c == ['zebricek', 'vstup']:
            if not stejne(str(self.telo()['heslo']).strip(), self.heslo): return self.odpovez('Heslo nesedí.', kod=403)
            return self.odpovez('', kod=204, **self.susenka())
        if not self.pusten(): return self.odpovez(ZAMCENO, kod=401)
        if len(c) != 2 or c[0] != 'zebricek' or c[1] not in ZMENY: return self.odpovez('Tahle stránka tu není.', kod=404)
        D = zmen(self.uloziste.nacti() or PRAZDNO, c[1], self.telo()); self.uloziste.uloz(D); self.posli(D)
    def do_GET(self): self.obsluz(self.cteni)
    def do_POST(self): self.obsluz(self.zapis)
ZAMCENO = 'Heslo se změnilo. Otevřete nový odkaz od party a zápis zopakujte.'

if __name__ == '__main__':
    handler.uloziste, handler.heslo = Pamet(), 'zkusebni-heslo-1234'
    print(f'Žebříček na zkoušku: http://localhost:8766/zebricek#klic={handler.heslo}\nData jsou jen v paměti, ukončíte ho Ctrl+C', flush=True)
    try: ThreadingHTTPServer(('127.0.0.1', 8766), handler).serve_forever()
    except KeyboardInterrupt: pass
