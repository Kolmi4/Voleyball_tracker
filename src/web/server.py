"""Stránka počítadla jen pro tenhle počítač: seznam zápasů a stránka každého z nich. Skládá je z hotových výsledků out/nove/<zápas>/ a videí data/raw/. Zapisuje jen jména hráčů do out/nove/<zápas>/jmena.json.
Použití: server.py [--data složka projektu s out a data] [--port 8765]"""
import argparse, cv2, functools, glob, json, numpy as np, os, pickle, re, threading, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zapas import ID, TADY, data, pisky, polohy, vloz
from statistiky import rychlosti, statistiky

def video(cesta):
    """(čas natočení, délka v sekundách). Z metadat se bere jen čas, může v nich být i poloha."""
    cas = None
    with open(cesta, 'rb') as f:
        while len(h := f.read(8)) == 8:
            n = int.from_bytes(h[:4], 'big') - 8
            if n == -7: n = int.from_bytes(f.read(8), 'big') - 16          # velikost přes 4 GB je zapsaná až za typem
            if n < 0: break
            if h[4:] == b'moov':
                m = re.search(rb'(\d{4}-\d\d-\d\dT\d\d:\d\d):\d\d[+-]\d\d', f.read(n)); cas = m and m[1].decode(); break
            f.seek(n, 1)
    c = cv2.VideoCapture(cesta); fps = c.get(cv2.CAP_PROP_FPS); return cas, c.get(cv2.CAP_PROP_FRAME_COUNT) / fps if fps else None

@functools.lru_cache(256)
def zapas(udalosti, players, film, zmeneno):
    """Data stránky zápasu. Počítá se jednou, znovu až když se změní soubory."""
    d = json.load(open(udalosti, encoding='utf-8')); PL = pickle.load(open(players, 'rb')); s = statistiky(d['surove'], (), d.get('skoky', ())); pol = polohy(PL, s['vymeny'])
    cas, delka = video(film) if film else (None, None)
    nazev = 'Zápas ' + ('{2}. {1}. {0}, {3}:{4:02}'.format(*map(int, re.findall(r'\d+', cas))) if cas else os.path.basename(os.path.dirname(udalosti)))
    return data(s | dict(jmena={k: k for k in ID}, metry={k: round(pol[k]['m'], 1) for k in ID}, rychlost=rychlosti(PL, s['vymeny'])), PL, nazev) | dict(zpet='/', cas=cas, delka=delka)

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

def jmena(udalosti):
    p = os.path.join(os.path.dirname(udalosti), 'jmena.json')
    return {k: k for k in ID} | (json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {})

def zapasy(koren):
    """({jméno složky: data}, [složky, které nejdou načíst]). Rozpracovaný nebo poškozený zápas nesmí shodit ostatní."""
    Z, chyby = {}, []
    for n, (u, p, film) in soubory(koren).items():
        try: Z[n] = zapas(u, p, film, tuple(os.path.getmtime(x) for x in (u, p, film) if x)) | dict(jmena=jmena(u))
        except Exception: traceback.print_exc(); chyby.append(n)
    return Z, chyby

def seznam(Z, chyby):
    radky = [dict(odkaz=f'/zapas/{n}', **{c: z[c] for c in ('nazev', 'cas', 'delka', 'skore', 'jmena', 'slapano', 'stred')}, body=[r['vitez'] for r in z['vymeny']], dopady=[r['dopad'] for r in z['vymeny']]) for n, z in Z.items()]
    return vloz('zapasy.html', dict(zapasy=sorted(radky, key=lambda z: z['cas'] or '', reverse=True), chyby=chyby, pisky=pisky()))

class Stranka(BaseHTTPRequestHandler):
    zamek = threading.Lock()                                               # stejný zápas se nepočítá dvakrát najednou
    def domaci(self): return self.headers.get('Host', '').rsplit(':', 1)[0] in ('localhost', '127.0.0.1')      # cizí web se sem přes vlastní doménu nedostane
    def do_POST(self):
        """Uloží jména hráčů zápasu. Prázdné jméno se neuloží a hráč zůstane jako A1 až B2."""
        if not self.domaci() or self.headers.get('Origin') != f"http://{self.headers['Host']}": return self.send_error(403)      # jen formulář z téhle stránky
        c = self.path.strip('/').split('/'); S = soubory(self.server.koren)
        if len(c) != 3 or c[0] != 'zapas' or c[2] != 'jmena' or c[1] not in S: return self.send_error(404)
        try: J = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 10000))); J = {k: J[k].strip()[:24] for k in ID if J.get(k, '').strip()}
        except (ValueError, AttributeError): return self.send_error(400)
        p = os.path.join(os.path.dirname(S[c[1]][0]), 'jmena.json')
        with self.zamek:
            with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(J, f, ensure_ascii=False)
            os.replace(p + '.tmp', p)                                      # při pádu uprostřed zůstane starý soubor celý
        self.send_response(204); self.end_headers()
    def do_GET(self):
        if not self.domaci(): return self.send_error(403)
        c = self.path.split('?')[0].strip('/').split('/'); h = None
        with self.zamek:
            if c == [''] or len(c) == 2 and c[0] == 'zapas':
                Z, chyby = zapasy(self.server.koren); typ = 'text/html; charset=utf-8'
                h = seznam(Z, chyby).encode() if c == [''] else vloz('zapas.html', Z[c[1]]).encode() if c[1] in Z else None
            elif len(c) == 5 and c[0] == 'zapas' and c[2] == 'foto' and c[3] in ID and c[4].isdecimal():
                _, p, film = soubory(self.server.koren).get(c[1], (None,) * 3); typ = 'image/jpeg'
                F = fotky(p, film, c[3], os.path.getmtime(p)) if film else []; h = F[int(c[4]) % len(F)] if F else None
        if h is None: return self.send_error(404)
        self.send_response(200); [self.send_header(*x) for x in (('Content-Type', typ), ('Content-Length', str(len(h))), ('Cache-Control', 'no-store'))]; self.end_headers(); self.wfile.write(h)

class Server(ThreadingHTTPServer):
    allow_reuse_address = False                                            # ve Windows by jinak šlo spustit dva servery na stejném portu bez chyby

if __name__ == '__main__':
    a = argparse.ArgumentParser(); a.add_argument('--data', default=os.path.dirname(os.path.dirname(TADY))); a.add_argument('--port', type=int, default=8765); ap, a = a, a.parse_args()
    if not os.path.isdir(os.path.join(a.data, 'out', 'nove')): ap.error(f've složce {os.path.abspath(a.data)} není out/nove s hotovými zápasy, zadejte jinou přes --data')
    try: s = Server(('127.0.0.1', a.port), Stranka)
    except OSError: ap.error(f'port {a.port} je obsazený, počítadlo už nejspíš běží na http://localhost:{a.port}')
    s.koren = a.data; print(f'Počítadlo běží na http://localhost:{a.port}, ukončíte ho Ctrl+C', flush=True)
    try: s.serve_forever()
    except KeyboardInterrupt: pass
