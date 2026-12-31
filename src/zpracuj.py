"""Celý zápas z videa a čtyř rohů kurtu. Použití: python src/zpracuj.py out/nove/<zápas> [--rychle]
S --rychle hledá hráče a míč menší model: stíhá zhruba skutečný čas, ale přehlédne o něco víc doteků. Po zápase jde pustit znovu bez něj, výsledky se přepíšou.
Ve složce je rohy.json (video = celá cesta, cas, roh). Výsledkem je players_nid.pkl a úplně nakonec udalosti.json.
Průběh je v stav.json: {"hotovo": 0-100, "zbyva": minuty nebo null}, při chybě {"chyba": věta pro uživatele}. Skóre dosud spočítané části je v prubeh.json, viz prubezne.py.
Snímky jdou z ffmpeg rovnou do paměti, na disk se neukládají. Přerušený výpočet příště naváže tam, kam se dostal."""
import os; os.environ['OPENBLAS_NUM_THREADS'] = '1'      # před numpy: víc vláken než povolených jader se navzájem brzdí (přiřazení jmen 65 s místo 0,5 s)
import ctypes, cv2, json, math, numpy as np, pickle, shutil, subprocess, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
TADY = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [TADY, os.path.join(TADY, 'calibration'), os.path.join(TADY, 'tracking')]
KUS, KROK_OSOB, ZPET, DAL = 40, 3, 152, 64      # snímků najednou; hráči se hledají jen na každém třetím; kolik snímků okolo stačí k rozhodnutí, kde hledat míč i detektorem (KUS a DAL jsou násobky ball_motion.BLOK)
POSKOZENE = 'Video se nepodařilo přečíst až do konce, soubor je asi poškozený.'
FF = ['ffmpeg', '-v', 'error', '-nostdin', '-hwaccel', 'auto']; ZMENSI = "scale=-2:'min(1080,ih)'"      # hwaccel: video rozbaluje grafická karta, a když neumí, procesor; ze 4K stačí 1080p

class Chyba(Exception):
    """Chyba, které má uživatel rozumět."""

def pozadi(jader):
    """Nízká priorita a jen část procesoru, dědí to i ffmpeg a pomocné procesy. Ostatní programy tak mají přednost a počítač se nezasekává."""
    if os.name != 'nt': return os.nice(10)
    k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p; ja = ctypes.c_void_p(k.GetCurrentProcess()); k.SetPriorityClass(ja, 0x40)      # IDLE_PRIORITY_CLASS
    if os.cpu_count() >= 2 * jader: k.SetProcessAffinityMask(ja, ctypes.c_size_t(sum(4 ** i for i in range(jader))))      # každé druhé vlákno = celá jádra

def uloz(cesta, data):
    """Zapíše soubor najednou, takže ho nikdo neuvidí napůl."""
    with open(cesta + '.tmp', 'wb') as f: f.write(data)
    for i in range(50):
        try: return os.replace(cesta + '.tmp', cesta)
        except PermissionError:                                            # Windows: soubor zrovna někdo čte
            if i == 49: raise
            time.sleep(.1)

def krok(fps):
    """Kolikátý snímek videa se bere, aby jich bylo 30 za sekundu, na které je výpočet nastavený."""
    from udalosti import FPS
    k = max(1, round(fps / FPS))
    if abs(fps / k / FPS - 1) > .05: raise Chyba(f'Video má {fps:.0f} snímků za sekundu, výpočet umí jen 30, 60 nebo 120.')
    return k

def po_kusech(cti, vyska, sirka, n=KUS):
    """Proud nezabalených snímků yuv420p rozdělí na seznamy po n snímcích."""
    kus = []
    while b := cti(vyska * sirka * 3 // 2):
        if len(b) < vyska * sirka * 3 // 2: raise Chyba(POSKOZENE)
        kus.append(np.frombuffer(b, np.uint8).reshape(-1, sirka))
        if len(kus) == n: yield kus; kus = []
    if kus: yield kus

def snimky(video, k, vyska, sirka, od=0):
    """Každý k-tý snímek videa počínaje od-tým z nich."""
    p = subprocess.Popen(FF + ['-i', video, '-map', '0:v:0', '-vf', f'select=not(mod(n\\,{k}))*gte(n\\,{od * k}),{ZMENSI}', '-fps_mode', 'passthrough', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
    try:
        yield from po_kusech(p.stdout.read, vyska, sirka)
        if p.wait(): raise Chyba(POSKOZENE)
    finally: p.kill()

def spocitej(slozka, stav, rychle=False):
    ve = lambda n: os.path.join(slozka, n); koren = os.path.join(slozka, '..', '..', '..'); vahy = os.path.join(koren, 'weights', f'yolox_{"s" if rychle else "m"}.onnx')
    try: J = json.load(open(ve('rohy.json'), encoding='utf-8')); video = J['video']; cas = float(J['cas']); np.float64(J['roh']).reshape(4, 2)
    except (OSError, ValueError, KeyError, TypeError): raise Chyba('Chybí rohy kurtu, označ je znovu.')
    for c, veta in ((video, f'Video {video} nejde najít.'), (vahy, f'Chybí soubor weights/{os.path.basename(vahy)}.')):
        if not os.path.exists(c): raise Chyba(veta)
    if not shutil.which('ffmpeg'): raise Chyba('Na počítači není nainstalovaný program ffmpeg.')
    os.environ['ZABER'] = ve('rohy.json')                                  # výřezy se odvodí z rohů
    import ball_motion, identita, motion, players, prubezne, skoky, udalosti, yolox; from zaber import JADRA, V, nacti; pozadi(JADRA)
    c = cv2.VideoCapture(video); fps = c.get(cv2.CAP_PROP_FPS); k = krok(fps); celkem = max(1, int(c.get(cv2.CAP_PROP_FRAME_COUNT)) // k); c.release()
    ref = subprocess.run(FF + ['-ss', f'{max(0, cas - .9 / fps):.4f}', '-i', video, '-map', '0:v:0', '-frames:v', '1', '-vf', ZMENSI, '-c:v', 'png', '-f', 'image2pipe', '-'], stdout=subprocess.PIPE).stdout      # snímek, který byl v tom čase vidět
    if not ref: raise Chyba('Z videa nejde načíst snímek, na kterém jsou označené rohy.')
    SC = ball_motion.SC = nacti(ref).shape[0] / 720; naM = players.G @ np.diag([1/SC, 1/SC, 1]); cv2.setNumThreads(1); ses = yolox.session(vahy)
    H, Hz, Q, D, X, C = [], [], [], {}, {}, []; okno, zac, do, hot, u, nacteno = [], 0, 0, 0, 0, 0; mic = []; t0 = time.time(); motion.init(ref)      # okno = snímky od čísla zac; do = kam jsou zadaní kandidáti na míč, hot = kam je hotový i detektor míče, u = na kolika snímcích běžel
    zaznam, Z = prubezne.otevri(ve('prubeh.pkl'), dict(rohy=J, rychle=rychle, krok=k, SC=SC))
    for z in Z: H += list(z['H']); Hz += list(z['Hz']); Q += z['Q']; D.update(enumerate(z['D'], len(C))); X.update(enumerate(z['X'], len(C))); C += list(z['C'])
    znovu = hot = do = len(C); zac = max(0, hot - ball_motion.OKOLI) // KUS * KUS; del H[zac:], Hz[zac:], Q[zac:]; h0 = zac / celkem * .97      # znovu = snímky do něj už jsou hotové; číst se musí kousek před ním a na začátku kusu, pak vyjde totéž jako bez přerušení
    smaz = lambda *N: [os.remove(ve(n)) for n in N if os.path.exists(ve(n))]
    if znovu: print(f'navazuju od snímku {znovu}', flush=True)
    else: smaz('prubeh.json')                                              # skóre z jiných rohů nebo modelu už neplatí
    vedle = subprocess.Popen([sys.executable, '-X', 'utf8', os.path.join(TADY, 'prubezne.py'), slozka], stdin=subprocess.PIPE)      # skóre během výpočtu
    def osoby(b): im = nacti(b); L = yolox.detect(ses, im, V['vyrezy'][1:], (0,)); return L, {q[1:]: v for q in L if (v := identita.vzhled(im, q[1:])) is not None}
    def mice(b, p): return yolox.detect(ses, nacti(b), yolox.vyrez_mice(p, V['vyrezy'][:2], SC), (32,))
    def kandidati(okno, zac, n):
        """Míč podle pohybu do snímku n."""
        nonlocal nacteno
        z = max(0, len(C) - ball_motion.OKOLI); C.extend(ball_motion.kandidati(okno[z - zac:], H[z:], len(C) - z, n - z, max(0, nacteno - z))); nacteno = zac + len(okno)
    def dohledej(hotovo, okno, zac, n, kon):
        """Míč detektorem na snímcích hot až kon, kde si pohyb není jistý; hotovo = kandidáti do snímku n. Běží souběžně s dalšími kusy, ty už sahají jen na pozdější snímky."""
        nonlocal hot, u
        hotovo.result(); od = max(0, hot - ZPET); players.dopln_osoby(D, X, Hz, KROK_OSOB, hot, n)
        chci = {od + i: p for i, p in ball_motion.nejiste(np.array(C[od:n], np.float64), np.array(H[od:n]), [D[i] for i in range(od, n)]).items() if hot <= od + i < kon}
        for i, L in zip(chci, det.map(mice, [okno[i - zac] for i in chci], chci.values())): D[i] = D[i] + L
        if kon > hot: r = range(hot, kon); prubezne.pis(zaznam, dict(H=np.array(H[hot:kon]), Hz=np.array(Hz[hot:kon]), Q=Q[hot:kon], C=np.array(C[hot:kon], np.float64), D=[D[i] for i in r], X=[X[i] for i in r], konec=kon == n))      # jen u posledního kusu je detektor hotový až do konce
        hot = max(hot, kon); u += len(chci)
    with ThreadPoolExecutor(JADRA) as p, ThreadPoolExecutor(1) as bok, ThreadPoolExecutor(1) as sit, ThreadPoolExecutor(1) as cteni, ThreadPoolExecutor(3) as det:
        video = snimky(video, k, *nacti(ref).shape[:2], zac); dalsi = cteni.submit(next, video, None)      # další kus se čte předem
        while kus := dalsi.result():
            dalsi = cteni.submit(next, video, None); a = len(H); I = range(-(-max(a, znovu) // KROK_OSOB) * KROK_OSOB, a + len(kus), KROK_OSOB)
            M = [p.submit(motion.blok, kus[i:i+10], np.array([H[-1], Hz[-1]]) if H else None) for i in range(0, len(kus), 10)]
            for i, (L, x) in zip(I, det.map(osoby, [kus[i - a] for i in I])): D[i], X[i] = L, x
            r = sum((m.result() for m in M), []); h = motion.dopln([np.array([H[-1], Hz[-1]]) if H else np.array([np.eye(3)] * 2)] + [q[0] for q in r])[0][1:]; H += list(h[:, 0]); Hz += list(h[:, 1]); Q += [q[1] for q in r]
            for i in I: X[i] = {b: X[i][b] for _, b in players.na_kurtu(D[i], naM @ Hz[i], SC) if b in X[i]}      # vzhled jen u těch, kdo můžou být hráči
            while len(mic) > 4: mic.pop(0).result()                          # nejvýš pět rozdělaných kusů, ať snímky nezaplní paměť
            z = max(0, min(hot, do - ball_motion.OKOLI)); okno = (okno + kus)[z - zac:]; zac = z; do = max(do, len(H) - ball_motion.OKOLI); h = min(1, len(H) / celkem) * .97; stav(100 * h, (time.time() - t0) * (1 - h) / (h - h0) / 60 if a else None)
            if do: mic.append(sit.submit(dohledej, bok.submit(kandidati, okno, zac, do), okno, zac, do, do - DAL))
        if not H: raise Chyba('Ve videu není žádný obraz.')
        mic.append(sit.submit(dohledej, bok.submit(kandidati, okno, zac, len(H)), okno, zac, len(H), len(H))); [m.result() for m in mic]
    print(f'průchod videem {time.time() - t0:.0f} s, detektor míče na {u / len(H):.0%} snímků', flush=True); H, Hz, C = np.array(H), np.array(Hz), np.array(C, np.float64)
    np.savez(ve('motion.npz'), H=H, Hz=Hz, q=np.array(Q), start=0, ref=round(cas * fps / k), scale=SC); pickle.dump(D, open(ve('yolox.pkl'), 'wb'))
    ball_motion.draha(C, H, 0, ve('ball.pkl'), ve('yolox.pkl'))
    R = players.run(ve('motion.npz'), ve('yolox.pkl'), os.devnull); R, _ = identita.oprav(R, {f: {j: X[f][b] for j, (b, _) in v.items() if b in X[f]} for f, v in R.items()}); uloz(ve('players_nid.pkl'), pickle.dumps(R))
    d = udalosti.vysledek(*map(ve, ('motion.npz', 'ball.pkl', 'players_nid.pkl'))); d.update(skoky=skoky.najdi(Hz, 0, SC, D, R), krok=k, rychle=rychle); stav(100, 0)      # krok = číslo snímku ve videu je krok × snimek
    uloz(ve('udalosti.json'), json.dumps(d, ensure_ascii=False, indent=1).encode()); vedle.stdin.close(); vedle.wait(); zaznam.close(); smaz('prubeh.pkl', 'prubeh.json', 'prubeh.json.tmp')

if __name__ == '__main__':
    A = [a for a in sys.argv[1:] if a != '--rychle']; rychle = '--rychle' in sys.argv; sys.argv = sys.argv[:1]      # moduly si při načtení čtou parametry
    if len(A) != 1 or not os.path.isdir(A[0]): raise SystemExit('Použití: python src/zpracuj.py out/nove/<zápas> [--rychle]')
    for s in (sys.stdout, sys.stderr): s.reconfigure(encoding='utf-8', errors='replace')
    slozka = os.path.abspath(A[0]); zapis = lambda d: uloz(os.path.join(slozka, 'stav.json'), json.dumps(d, ensure_ascii=False).encode()); t = time.time()
    stav = lambda h, zbyva: zapis(dict(hotovo=int(h), zbyva=None if zbyva is None else math.ceil(zbyva)))
    try: stav(0, None); spocitej(slozka, stav, rychle); print(f'hotovo za {time.time() - t:.0f} s')
    except BaseException as e:
        traceback.print_exc(); zapis(dict(chyba=str(e) if isinstance(e, Chyba) else 'Výpočet se nepodařilo dokončit.')); sys.exit(1)
