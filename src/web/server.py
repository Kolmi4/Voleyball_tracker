"""Stránka počítadla pro tenhle počítač, s --wifi i pro ostatní zařízení v domácí síti: seznam zápasů, stránka každého z nich a hráči přes všechny zápasy. Skládá je z hotových výsledků out/nove/<zápas>/ a videí data/raw/. Zapisuje jen jména hráčů a opravy skóre do out/nove/<zápas>/jmena.json a opravy.json.
Použití: server.py [--data složka projektu s out a data] [--port 8765] [--wifi]"""
import argparse, cv2, functools, glob, ipaddress, json, numpy as np, os, pickle, re, socket, threading, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zapas import ID, TADY, data, pisky, polohy, vloz
from hraci import drahy, hraci
from opravy import opravene, zkontroluj
from statistiky import FPS, rychlosti

def video(cesta):
    """(čas natočení, délka v sekundách, snímků za sekundu). Z metadat se bere jen čas, může v nich být i poloha."""
    cas = None
    with open(cesta, 'rb') as f:
        while len(h := f.read(8)) == 8:
            n = int.from_bytes(h[:4], 'big') - 8
            if n == -7: n = int.from_bytes(f.read(8), 'big') - 16          # velikost přes 4 GB je zapsaná až za typem
            if n < 0: break
            if h[4:] == b'moov':
                m = re.search(rb'(\d{4}-\d\d-\d\dT\d\d:\d\d):\d\d[+-]\d\d', f.read(n)); cas = m and m[1].decode(); break
            f.seek(n, 1)
    c = cv2.VideoCapture(cesta); fps = c.get(cv2.CAP_PROP_FPS); return cas, c.get(cv2.CAP_PROP_FRAME_COUNT) / fps if fps else None, fps

@functools.lru_cache(256)
def zapas(udalosti, players, film, zmeneno, opravy):
    """Data stránky zápasu i s opravami skóre (JSON). Počítá se jednou, znovu až když se změní soubory nebo opravy."""
    d = json.load(open(udalosti, encoding='utf-8')); PL = pickle.load(open(players, 'rb')); s, p, nesedi = opravene(d['surove'], d.get('skoky', ()), json.loads(opravy)); pol = polohy(PL, s['vymeny'])
    rychlosti(PL, p['vymeny']); cas, delka, fps = video(film) if film else (None,) * 3
    nazev = 'Zápas ' + ('{2}. {1}. {0}, {3}:{4:02}'.format(*map(int, re.findall(r'\d+', cas))) if cas else os.path.basename(os.path.dirname(udalosti)))
    return data(s | dict(jmena={k: k for k in ID}, metry={k: round(pol[k]['m'], 1) for k in ID}, rychlost=rychlosti(PL, s['vymeny'])), PL, nazev) | dict(zpet='/', cas=cas, delka=delka, film=FPS / fps if fps else None, vypocet=p['skore'], nesedi=nesedi)      # film: čas výměny × tohle = čas ve videu

@functools.lru_cache(256)
def fotky(players, film, k, zmeneno, kolik=5):
    """Výřezy hráče z videa jako JPEG, aby bylo při psaní jmen vidět, kdo je kdo. Berou se velké záběry, kde ho nikdo nezakrývá, aspoň 3 s od sebe."""
    PL = pickle.load(open(players, 'rb')); vyska = np.median([p[k][0][3] for p in PL.values() if k in p] or [0]); kand, vyb, out = [], [], []
    for f, p in PL.items():
        if k not in p: continue
        x, y, w, h, j = p[k][0]; jini = [p[o][0] for o in p if o != k]
        if h < 1.35 * vyska and all(min(x + w, X + W) <= max(x, X) or min(y + h, Y + H) <= max(y, Y) for X, Y, W, H, _ in jini): kand.append((h * j, f))      # vyšší rámeček bývá výskok nebo ruce nad hlavou
    for _, f in sorted(kand, reverse=True):
        if len(vyb) < kolik and all(abs(f - g) > 90 for g in vyb): vyb.append(f)
    c = cv2.VideoCapture(film)
    for f in vyb:
        c.set(cv2.CAP_PROP_POS_FRAMES, f); ok, im = c.read()
        if not ok: continue
        x, y, w, h, _ = PL[f][k][0]; v = min(h * 1.2, im.shape[0]); s = v * 5 / 8; x0, y0 = (int(max(0, min(m - d, a - d / 2))) for a, d, m in ((x + w / 2, s, im.shape[1]), (y + h / 2, v, im.shape[0])))
        out.append(cv2.imencode('.jpg', cv2.resize(im[y0:y0 + int(v), x0:x0 + int(s)], (300, 480), interpolation=cv2.INTER_CUBIC), [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes())
    return out

def soubory(koren):
    """{jméno složky: (udalosti, players, video nebo None)}"""
    out = {}
    for u in sorted(glob.glob(os.path.join(glob.escape(koren), 'out', 'nove', '*', 'udalosti.json'))):
        n = os.path.basename(os.path.dirname(u)); out[n] = u, os.path.join(os.path.dirname(u), 'players_nid.pkl'), next(iter(glob.glob(os.path.join(glob.escape(koren), 'data', 'raw', f'*{glob.escape(n)}.*'))), None)
    return out

def vedle(udalosti, soubor, jinak):
    """JSON, který si stránka uložila vedle výsledků zápasu."""
    p = os.path.join(os.path.dirname(udalosti), soubor)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else jinak

def slozeny(u, p, film, opravy=None):
    return zapas(u, p, film, tuple(os.path.getmtime(x) for x in (u, p, film) if x), json.dumps(vedle(u, 'opravy.json', []) if opravy is None else opravy)) | dict(jmena={k: k for k in ID} | vedle(u, 'jmena.json', {}))

def zapasy(koren):
    """({jméno složky: data}, [složky, které nejdou načíst]). Rozpracovaný nebo poškozený zápas nesmí shodit ostatní."""
    Z, chyby = {}, []
    for n, (u, p, film) in soubory(koren).items():
        try: Z[n] = slozeny(u, p, film)
        except Exception: traceback.print_exc(); chyby.append(n)
    return Z, chyby

def seznam(Z, chyby):
    radky = [dict(odkaz=f'/zapas/{n}', **{c: z[c] for c in ('nazev', 'cas', 'delka', 'skore', 'jmena', 'slapano', 'stred')}, body=[r['vitez'] for r in z['vymeny']], dopady=[r['dopad'] for r in z['vymeny'] if r['primo']]) for n, z in Z.items()]
    return vloz('zapasy.html', dict(zapasy=sorted(radky, key=lambda z: z['cas'] or '', reverse=True), chyby=chyby, pisky=pisky()))

def lide(koren, Z, chyby):
    S = soubory(koren); H, chybi = hraci(Z, {n: drahy(*S[n][:2], tuple(os.path.getmtime(x) for x in S[n][:2])) for n in Z})
    return vloz('hraci.html', dict(hraci=H, chybi=chybi, chyby=chyby, pisky=pisky()))

class Stranka(BaseHTTPRequestHandler):
    zamek = threading.Lock()                                               # stejný zápas se nepočítá dvakrát najednou
    def domaci(self):
        """Pustí jen zařízení z domácí sítě, a to pod adresou, na kterou se opravdu připojilo. Cizí web se sem přes vlastní doménu nedostane."""
        return ipaddress.ip_address(self.client_address[0]).is_private and self.headers.get('Host', '').rsplit(':', 1)[0] in ('localhost', self.connection.getsockname()[0])
    def do_POST(self):
        """Uloží jména hráčů nebo opravy skóre. Prázdné jméno se neuloží a hráč zůstane jako A1 až B2. Po opravě vrátí přepočítaný zápas."""
        if not self.domaci() or self.headers.get('Origin') != f"http://{self.headers['Host']}": return self.send_error(403)      # jen formulář z téhle stránky
        c = self.path.strip('/').split('/'); S = soubory(self.server.koren)
        if len(c) != 3 or c[0] != 'zapas' or c[2] not in ('jmena', 'opravy') or c[1] not in S: return self.send_error(404)
        u = S[c[1]][0]; p = os.path.join(os.path.dirname(u), c[2] + '.json'); h = b''
        try:
            J = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 100000)))
            J = {k: J[k].strip()[:24] for k in ID if J.get(k, '').strip()} if c[2] == 'jmena' else zkontroluj(J, json.load(open(u, encoding='utf-8'))['surove'])
        except (ValueError, AttributeError): return self.send_error(400)
        with self.zamek:
            if c[2] == 'opravy': h = json.dumps({k: v for k, v in slozeny(*S[c[1]], J).items() if k != 'pisky'}, ensure_ascii=False).encode()      # nejdřív spočítat, až pak uložit
            with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(J, f, ensure_ascii=False)
            os.replace(p + '.tmp', p)                                      # při pádu uprostřed zůstane starý soubor celý
        self.odpovez(h, 'application/json; charset=utf-8') if h else (self.send_response(204), self.end_headers())
    def odpovez(self, h, typ):
        self.send_response(200); [self.send_header(*x) for x in (('Content-Type', typ), ('Content-Length', str(len(h))), ('Cache-Control', 'no-store'))]; self.end_headers(); self.wfile.write(h)
    def video(self, cesta):
        """Kus videa, o který si prohlížeč řekl. Bez toho by nešlo skočit rovnou na výměnu."""
        n = os.path.getsize(cesta); m = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', '')); od, do = 0, n - 1
        if m and m[1]: od, do = int(m[1]), min(int(m[2] or n), n - 1)
        elif m and m[2]: od = max(0, n - int(m[2]))
        if od > do: return self.send_error(416)
        self.send_response(206 if m else 200); [self.send_header(*x) for x in (('Content-Type', 'video/mp4'), ('Accept-Ranges', 'bytes'), ('Content-Length', str(do - od + 1)), ('Cache-Control', 'no-store'))]
        if m: self.send_header('Content-Range', f'bytes {od}-{do}/{n}')
        self.end_headers()
        with open(cesta, 'rb') as f:
            f.seek(od); zbyva = do - od + 1
            try:
                while zbyva > 0 and (b := f.read(min(zbyva, 1 << 18))): self.wfile.write(b); zbyva -= len(b)
            except ConnectionError: pass                                   # prohlížeč skočil jinam a zbytek už nechce
    def do_GET(self):
        if not self.domaci(): return self.send_error(403)
        c = self.path.split('?')[0].strip('/').split('/'); h = None
        if len(c) == 3 and c[0] == 'zapas' and c[2] == 'video': film = soubory(self.server.koren).get(c[1], (None,) * 3)[2]; return self.video(film) if film else self.send_error(404)
        with self.zamek:
            if c in ([''], ['hraci']) or len(c) == 2 and c[0] == 'zapas':
                Z, chyby = zapasy(self.server.koren); typ = 'text/html; charset=utf-8'
                h = seznam(Z, chyby).encode() if c == [''] else lide(self.server.koren, Z, chyby).encode() if c == ['hraci'] else vloz('zapas.html', Z[c[1]]).encode() if c[1] in Z else None
            elif len(c) == 5 and c[0] == 'zapas' and c[2] == 'foto' and c[3] in ID and c[4].isdecimal():
                _, p, film = soubory(self.server.koren).get(c[1], (None,) * 3); typ = 'image/jpeg'
                F = fotky(p, film, c[3], os.path.getmtime(p)) if film else []; h = F[int(c[4]) % len(F)] if F else None
        if h is None: return self.send_error(404)
        self.odpovez(h, typ)

class Server(ThreadingHTTPServer):
    allow_reuse_address = False                                            # ve Windows by jinak šlo spustit dva servery na stejném portu bez chyby
    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'): self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)      # a to ani jeden s --wifi a druhý bez
        super().server_bind()

def adresa():
    """Adresa počítače v domácí síti. Nic se neposílá, systém jen vybere, kudy by to šlo."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.connect(('10.255.255.255', 1)); return s.getsockname()[0]

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--data', default=os.path.dirname(os.path.dirname(TADY))); a.add_argument('--port', type=int, default=8765); a.add_argument('--wifi', action='store_true', help='pustí i ostatní zařízení v domácí síti'); ap, a = a, a.parse_args()
    if not os.path.isdir(os.path.join(a.data, 'out', 'nove')): ap.error(f've složce {os.path.abspath(a.data)} není out/nove s hotovými zápasy, zadejte jinou přes --data')
    try: sit = a.wifi and adresa()
    except OSError: ap.error('počítač není připojený k síti, spusťte server bez --wifi')
    try: s = Server(('0.0.0.0' if sit else '127.0.0.1', a.port), Stranka)
    except OSError: ap.error(f'port {a.port} je obsazený, počítadlo už nejspíš běží na http://localhost:{a.port}')
    s.koren = a.data; print(f'Počítadlo běží na http://localhost:{a.port}, ukončíte ho Ctrl+C' + (f'\nZ ostatních zařízení na stejné wifi: http://{sit}:{a.port}' if sit else ''), flush=True)
    try: s.serve_forever()
    except KeyboardInterrupt: pass
