"""Stránka počítadla pro tenhle počítač, s --wifi i pro ostatní zařízení v domácí síti: seznam zápasů, stránka každého z nich hráči přes všechny zápasy a žebříček s generátorem týmů (zebricek.py). Skládá je z hotových výsledků out/nove/<zápas>/ a videí data/raw/. Zapisuje jména hráčů, opravy skóre a rohy kurtu do out/nove/<zápas>/jmena.json, opravy.json a rohy.json a nové video do data/raw/ nebo do složky --videa, třeba na větším disku. Nový zápas umí i spočítat, viz vypocet.py.
Použití: server.py [--data složka projektu s out a data] [--port 8765] [--wifi] [--videa složka pro nová videa]"""
import argparse, cv2, functools, glob, ipaddress, json, numpy as np, os, pickle, re, shutil, socket, threading, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs
from zapas import ID, TADY, data, hodnoceni, mic, pisky, polohy, primo, vloz
from hraci import drahy, hraci
from zebricek import PRAZDNO, ZMENY, Chyba, Stare, zmen
from novy import PRIPONY, REZERVA, slozka, uloz_video, zkontroluj_rohy
from opravy import opravene, zkontroluj
from statistiky import FPS, rychlosti
from vypocet import bezi, cekajici, cti, spust, stav, zapomen, zastav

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
    return data(s | dict(jmena={k: k for k in ID}, metry={k: round(pol[k]['m'], 1) for k in ID}, rychlost=rychlosti(PL, s['vymeny'])), PL, nazev) | dict(zpet='/', cas=cas, delka=delka, film=FPS * d.get('krok', 1) / fps if fps else None, vypocet=p['skore'], nesedi=nesedi)      # film: čas výměny × tohle = čas ve videu

@functools.lru_cache(256)
def fotky(udalosti, players, film, k, zmeneno, kolik=5):
    """Výřezy hráče z videa jako JPEG, aby bylo při psaní jmen vidět, kdo je kdo. Berou se velké záběry, kde ho nikdo nezakrývá, aspoň 3 s od sebe."""
    PL = pickle.load(open(players, 'rb')); vyska = np.median([p[k][0][3] for p in PL.values() if k in p] or [0]); kand, vyb, out = [], [], []
    for f, p in PL.items():
        if k not in p: continue
        x, y, w, h, j = p[k][0]; jini = [p[o][0] for o in p if o != k]
        if h < 1.35 * vyska and all(min(x + w, X + W) <= max(x, X) or min(y + h, Y + H) <= max(y, Y) for X, Y, W, H, _ in jini): kand.append((h * j, f))      # vyšší rámeček bývá výskok nebo ruce nad hlavou
    for _, f in sorted(kand, reverse=True):
        if len(vyb) < kolik and all(abs(f - g) > 90 for g in vyb): vyb.append(f)
    c = cv2.VideoCapture(film); krok = json.load(open(udalosti, encoding='utf-8')).get('krok', 1)      # u 60 snímků za sekundu se počítal každý druhý
    for f in vyb:
        c.set(cv2.CAP_PROP_POS_FRAMES, f * krok); ok, im = c.read()
        if not ok: continue
        x, y, w, h = (q * max(1, im.shape[0] / 1080) for q in PL[f][k][0][:4])      # větší video si výpočet zmenšil na 1080
        v = min(h * 1.2, im.shape[0]); s = v * 5 / 8; x0, y0 = (int(max(0, min(m - d, a - d / 2))) for a, d, m in ((x + w / 2, s, im.shape[1]), (y + h / 2, v, im.shape[0])))
        out.append(cv2.imencode('.jpg', cv2.resize(im[y0:y0 + int(v), x0:x0 + int(s)], (300, 480), interpolation=cv2.INTER_CUBIC), [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes())
    return out

def najdi_film(koren, n):
    """Video zápasu. U nových je jméno uložené s rohy, u starších se najde podle čísla."""
    try: j = vedle(os.path.join(koren, 'out', 'nove', n, 'udalosti.json'), 'rohy.json', {}).get('video')
    except (ValueError, AttributeError): j = None
    j = j and os.path.join(koren, 'data', 'raw', j); return j if j and os.path.exists(j) else next(iter(glob.glob(os.path.join(glob.escape(koren), 'data', 'raw', f'*{glob.escape(n)}.*'))), None)

def soubory(koren):
    """{jméno složky: (udalosti, players, video nebo None)}"""
    out = {}
    for u in sorted(glob.glob(os.path.join(glob.escape(koren), 'out', 'nove', '*', 'udalosti.json'))):
        n = os.path.basename(os.path.dirname(u)); out[n] = u, os.path.join(os.path.dirname(u), 'players_nid.pkl'), najdi_film(koren, n)
    return out

def vedle(udalosti, soubor, jinak):
    """JSON, který si stránka uložila vedle výsledků zápasu."""
    p = os.path.join(os.path.dirname(udalosti), soubor)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else jinak

def uloz(p, J):
    with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(J, f, ensure_ascii=False)
    os.replace(p + '.tmp', p)                                              # při pádu uprostřed zůstane starý soubor celý

def slozeny(u, p, film, opravy=None):
    return zapas(u, p, film, tuple(os.path.getmtime(x) for x in (u, p, film) if x), json.dumps(vedle(u, 'opravy.json', []) if opravy is None else opravy)) | dict(jmena={k: k for k in ID} | vedle(u, 'jmena.json', {}))

def zapasy(koren):
    """({jméno složky: data}, [složky, které nejdou načíst]). Rozpracovaný nebo poškozený zápas nesmí shodit ostatní."""
    Z, chyby = {}, []
    for n, (u, p, film) in soubory(koren).items():
        try: Z[n] = slozeny(u, p, film)
        except Exception: traceback.print_exc(); chyby.append(n)
    return Z, chyby

@functools.lru_cache(4)
def rozdelane(cesta, zmeneno):
    """Skóre z rozdělaného výpočtu, kolik je v něm výměn a posledních osm z nich. Vítěze té úplně poslední může změnit ještě další podání."""
    if not (d := cti(cesta)): raise FileNotFoundError(cesta)
    s = opravene(d['surove'], d.get('skoky', ()), [])[0]; V = s['vymeny']; dopady = [(mic({}, r)[1], hodnoceni(r)) for r in V]      # kde hráči stáli, se počítá až nakonec, místo dopadu je vidět i bez nich
    return dict(skore=s['skore'], vymen=len(V), body=[{c: r[c] for c in ('vitez', 'zdroj', 'autor', 'skore')} for r in V[-8:]], dopady=[g for g, h in dopady if primo(g, h)])

def kde_je(s):
    """Stav čekajícího zápasu, u počítaného i s tím, co z něj už je."""
    J = stav(s) | dict(prubeh=None); p = os.path.join(s, 'prubeh.json')
    if J['stav'] == 'bezi' and J['navaze']:      # bez navázání jsou v souboru ještě výsledky ze starých rohů
        try: J['prubeh'] = rozdelane(p, os.path.getmtime(p))
        except FileNotFoundError: pass                                     # první výsledky ještě nejsou, nebo výpočet právě skončil
        except Exception: traceback.print_exc()
    return J

def cekaji(koren):
    """Zápasy, které mají video a rohy kurtu, ale ještě ne výsledky: ([řádky seznamu], [složky, které nejdou načíst])."""
    out, chyby = [], []
    for s in cekajici(koren):
        n = os.path.basename(s)
        try: J = vedle(os.path.join(s, 'udalosti.json'), 'rohy.json', None); cas, delka, _ = video(najdi_film(koren, n)); out.append(dict(zapas=n, video=os.path.basename(J['video']), roh=J['roh'], casrohu=J['cas'], nazev=f'Zápas {n}', cas=cas, delka=delka, skore=[0, 0], jmena={k: k for k in ID}, slapano='', stred={}, body=[], dopady=[], **kde_je(s)))
        except Exception: traceback.print_exc(); chyby.append(n)
    return out, chyby

def videa(koren, kam):
    """{jméno souboru: cesta} videí z data/raw i ze složky pro nová."""
    return {e.name: e.path.replace('\\', '/') for s in (os.path.abspath(os.path.join(koren, 'data', 'raw')), kam) if os.path.isdir(s) for e in os.scandir(s) if os.path.splitext(e.name)[1].lower() in PRIPONY}

def seznam(koren, kam, Z, chyby):
    nove, spatne = cekaji(koren); hotova = {os.path.basename(f[2]) for f in soubory(koren).values() if f[2]}
    radky = [dict(odkaz=f'/zapas/{n}', **{c: z[c] for c in ('nazev', 'cas', 'delka', 'skore', 'jmena', 'slapano', 'stred')}, body=[r['vitez'] for r in z['vymeny']], dopady=[r['dopad'] for r in z['vymeny'] if r['primo']]) for n, z in Z.items()]
    return vloz('zapasy.html', dict(zapasy=sorted(radky + nove, key=lambda z: z['cas'] or '', reverse=True), chyby=chyby + spatne, videa={j: [os.path.getsize(c), j in hotova] for j, c in videa(koren, kam).items()}, volno=shutil.disk_usage(kam).free - REZERVA, pisky=pisky()))

def lide(koren, Z, chyby):
    S = soubory(koren); H, chybi = hraci(Z, {n: drahy(*S[n][:2], tuple(os.path.getmtime(x) for x in S[n][:2])) for n in Z})
    return vloz('hraci.html', dict(hraci=H, chybi=chybi, chyby=chyby, pisky=pisky()))

def zebricek(koren):
    """Ručně zapsané zápasy a hráči žebříčku. Poškozený soubor vyhodí chybu, aby se nepřepsal prázdným."""
    p = os.path.join(koren, 'out', 'zebricek.json')
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else PRAZDNO

class Stranka(BaseHTTPRequestHandler):
    zamek = threading.Lock()                                               # stejný zápas se nepočítá dvakrát najednou
    def domaci(self):
        """Pustí jen zařízení z domácí sítě, a to pod adresou, na kterou se opravdu připojilo. Cizí web se sem přes vlastní doménu nedostane."""
        return ipaddress.ip_address(self.client_address[0]).is_private and self.headers.get('Host', '').rsplit(':', 1)[0] in ('localhost', self.connection.getsockname()[0])
    def novy(self, koren, dotaz):
        """Uloží rohy kurtu a video, které přijde v těle. Prázdné tělo znamená, že video už tu je."""
        V = videa(koren, self.server.kam)
        try:
            q = {k: v[0] for k, v in parse_qs(dotaz).items()}; roh = zkontroluj_rohy(json.loads(q['roh'])); cas = float(q['cas']); delka = int(self.headers.get('Content-Length', 0)); jmeno = q['video']
            if not 0 <= cas < 86400 or delka < 0: raise ValueError
            cesta = uloz_video(self.server.kam, os.path.join(koren, 'out', 'nove'), V, jmeno, delka, self.rfile) if delka else V[jmeno]
            if not delka and bezi(os.path.join(koren, 'out', 'nove', slozka(os.path.basename(cesta)))): return self.send_error(409)      # výpočet si rohy přečetl na začátku
        except (ValueError, KeyError, TypeError): return self.send_error(400)
        except ConnectionError: return                                     # stránka kopírování zrušila
        except OSError: traceback.print_exc(); return self.send_error(507)
        c = cv2.VideoCapture(cesta); fps = c.get(cv2.CAP_PROP_FPS); obraz = c.read()[0]; c.release()
        if not (fps and obraz):                                            # v souboru není nic, co by šlo zpracovat
            if delka: os.remove(cesta)
            return self.send_error(415)
        n = slozka(os.path.basename(cesta)); s = os.path.join(koren, 'out', 'nove', n); os.makedirs(s, exist_ok=True)
        with self.zamek: zapomen(s); uloz(os.path.join(s, 'rohy.json'), dict(video=cesta, cas=round(cas, 3), snimek=int(cas * fps + .01), roh=roh))
        self.odpovez(json.dumps(dict(zapas=n)).encode(), 'application/json; charset=utf-8')
    def stavy(self): self.odpovez(json.dumps({os.path.basename(s): kde_je(s) for s in cekajici(self.server.koren)}, ensure_ascii=False).encode(), 'application/json; charset=utf-8')
    def vypocet(self, n, co):
        """Spustí nebo zastaví výpočet a vrátí, jak na tom zápasy jsou. Běží vždycky jen jeden, dva najednou by zabraly celý procesor."""
        S = {os.path.basename(s): s for s in cekajici(self.server.koren)}
        if n not in S: return self.send_error(404)
        try:
            with self.zamek:
                if co == 'zastavit': zastav(S[n])
                elif any(map(bezi, S.values())): return self.send_error(409)
                else: spust(self.server.koren, S[n])
        except OSError: traceback.print_exc(); return self.send_error(500)
        self.stavy()
    def zmena(self, co):
        """Uloží změnu žebříčku a vrátí nová data. Co se uložit nesmí, vrátí jako větu pro uživatele."""
        try:
            J = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 100000)))
            with self.zamek: D = zmen(zebricek(self.server.koren), co, J); uloz(os.path.join(self.server.koren, 'out', 'zebricek.json'), D)
        except Chyba as e: return self.odpovez(str(e).encode(), 'text/plain; charset=utf-8', 409 if isinstance(e, Stare) else 400)
        except (ValueError, KeyError, TypeError, AttributeError): return self.send_error(400)
        except OSError: traceback.print_exc(); return self.send_error(507)
        self.odpovez(json.dumps(D, ensure_ascii=False).encode(), 'application/json; charset=utf-8')
    def do_POST(self):
        """Uloží nový zápas, jména hráčů nebo opravy skóre, případně spustí či zastaví výpočet. Prázdné jméno se neuloží a hráč zůstane jako A1 až B2. Po opravě vrátí přepočítaný zápas."""
        if not self.domaci() or self.headers.get('Origin') != f"http://{self.headers['Host']}": return self.send_error(403)      # jen formulář z téhle stránky
        if self.path.startswith('/novy?'): return self.novy(self.server.koren, self.path[6:])
        c = self.path.strip('/').split('/')
        if len(c) == 2 and c[0] == 'zebricek' and c[1] in ZMENY: return self.zmena(c[1])
        if len(c) == 3 and c[0] == 'zapas' and c[2] in ('spocitat', 'zastavit'): return self.vypocet(c[1], c[2])
        S = soubory(self.server.koren)
        if len(c) != 3 or c[0] != 'zapas' or c[2] not in ('jmena', 'opravy') or c[1] not in S: return self.send_error(404)
        u = S[c[1]][0]; p = os.path.join(os.path.dirname(u), c[2] + '.json'); h = b''
        try:
            J = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 100000)))
            J = {k: J[k].strip()[:24] for k in ID if J.get(k, '').strip()} if c[2] == 'jmena' else zkontroluj(J, json.load(open(u, encoding='utf-8'))['surove'])
        except (ValueError, AttributeError): return self.send_error(400)
        with self.zamek:
            if c[2] == 'opravy': h = json.dumps({k: v for k, v in slozeny(*S[c[1]], J).items() if k != 'pisky'}, ensure_ascii=False).encode()      # nejdřív spočítat, až pak uložit
            uloz(p, J)
        self.odpovez(h, 'application/json; charset=utf-8') if h else (self.send_response(204), self.end_headers())
    def odpovez(self, h, typ, kod=200):
        self.send_response(kod); [self.send_header(*x) for x in (('Content-Type', typ), ('Content-Length', str(len(h))), ('Cache-Control', 'no-store'))]; self.end_headers(); self.wfile.write(h)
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
        if c == ['stav']: return self.stavy()
        if c == ['zebricek']: return self.odpovez(vloz('zebricek.html', zebricek(self.server.koren)).encode(), 'text/html; charset=utf-8')
        if c == ['zebricek.js']: return self.odpovez(open(os.path.join(TADY, 'zebricek.js'), 'rb').read(), 'text/javascript; charset=utf-8')
        if c == ['zebricek', 'data']: return self.odpovez(json.dumps(zebricek(self.server.koren), ensure_ascii=False).encode(), 'application/json; charset=utf-8')
        if len(c) == 3 and c[0] == 'zapas' and c[2] == 'video':
            f = c[1] in os.listdir(os.path.join(self.server.koren, 'out', 'nove')) and najdi_film(self.server.koren, c[1]); return self.video(f) if f else self.send_error(404)
        with self.zamek:
            if c in ([''], ['hraci']) or len(c) == 2 and c[0] == 'zapas':
                Z, chyby = zapasy(self.server.koren); typ = 'text/html; charset=utf-8'
                h = seznam(self.server.koren, self.server.kam, Z, chyby).encode() if c == [''] else lide(self.server.koren, Z, chyby).encode() if c == ['hraci'] else vloz('zapas.html', Z[c[1]]).encode() if c[1] in Z else None
            elif len(c) == 5 and c[0] == 'zapas' and c[2] == 'foto' and c[3] in ID and c[4].isdecimal():
                u, p, film = soubory(self.server.koren).get(c[1], (None,) * 3); typ = 'image/jpeg'
                F = fotky(u, p, film, c[3], os.path.getmtime(p)) if film else []; h = F[int(c[4]) % len(F)] if F else None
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
    a = argparse.ArgumentParser(); a.add_argument('--data', default=os.path.dirname(os.path.dirname(TADY))); a.add_argument('--port', type=int, default=8765); a.add_argument('--wifi', action='store_true', help='pustí i ostatní zařízení v domácí síti'); a.add_argument('--videa', help='kam se ukládají nová videa, jinak data/raw'); ap, a = a, a.parse_args()
    if not os.path.isdir(os.path.join(a.data, 'out', 'nove')): ap.error(f've složce {os.path.abspath(a.data)} není out/nove s hotovými zápasy, zadejte jinou přes --data')
    kam = os.path.abspath(a.videa or os.path.join(a.data, 'data', 'raw')).replace('\\', '/')
    try: os.makedirs(kam, exist_ok=True)
    except OSError: ap.error(f'složka pro nová videa {kam} nejde vytvořit, je ten disk připojený?')
    try: sit = a.wifi and adresa()
    except OSError: ap.error('počítač není připojený k síti, spusťte server bez --wifi')
    try: s = Server(('0.0.0.0' if sit else '127.0.0.1', a.port), Stranka)
    except OSError: ap.error(f'port {a.port} je obsazený, počítadlo už nejspíš běží na http://localhost:{a.port}')
    for x in glob.glob(os.path.join(glob.escape(kam), '*.cast')):      # kopie, kterou přerušilo vypnutí serveru
        try: os.remove(x)
        except OSError: pass
    s.koren, s.kam = a.data, kam; print(f'Počítadlo běží na http://localhost:{a.port}, ukončíte ho Ctrl+C' + (f'\nZ ostatních zařízení na stejné wifi: http://{sit}:{a.port}' if sit else ''), flush=True)
    try: s.serve_forever()
    except KeyboardInterrupt: pass
