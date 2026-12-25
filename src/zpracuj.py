"""Celý zápas z videa a čtyř rohů kurtu. Použití: python src/zpracuj.py out/nove/<zápas>
Ve složce je rohy.json (video = celá cesta, cas, roh). Výsledkem je players_nid.pkl a úplně nakonec udalosti.json.
Průběh je v stav.json: {"hotovo": 0-100, "zbyva": minuty nebo null}, při chybě {"chyba": věta pro uživatele}.
Snímky jdou z ffmpeg rovnou do paměti, na disk se neukládají.
shortcut: přerušený výpočet začíná znovu od začátku, ukládat ho průběžně, až to při dlouhých zápasech bude vadit."""
import ctypes, cv2, json, math, numpy as np, os, pickle, shutil, subprocess, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
from multiprocessing import Pool
TADY = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [TADY, os.path.join(TADY, 'calibration'), os.path.join(TADY, 'tracking')]
KUS, OKRAJ, KONEC = 400, 40, b'\xff\xd9'      # snímků najednou; snímky okolo potřebné pro medián v ball_motion; konec JPEG
FF = ['ffmpeg', '-v', 'error', '-nostdin']; JPEG = ['-map', '0:v:0', '-qscale:v', '2', '-c:v', 'mjpeg', '-f', 'image2pipe', '-']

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

def po_kusech(cti, n=KUS):
    """Proud JPEG za sebou rozdělí na seznamy po n snímcích."""
    zbytek, kus = b'', []
    while b := cti(1 << 20):
        *cele, zbytek = (zbytek + b).split(KONEC); kus += [c + KONEC for c in cele]
        while len(kus) >= n: yield kus[:n]; kus = kus[n:]
    if kus: yield kus

def snimky(video, k):
    p = subprocess.Popen(FF + ['-i', video, '-vf', f'select=not(mod(n\\,{k}))', '-fps_mode', 'passthrough'] + JPEG, stdout=subprocess.PIPE)
    try:
        yield from po_kusech(p.stdout.read)
        if p.wait(): raise Chyba('Video se nepodařilo přečíst až do konce, soubor je asi poškozený.')
    finally: p.kill()

def spocitej(slozka, stav):
    ve = lambda n: os.path.join(slozka, n); koren = os.path.join(slozka, '..', '..', '..'); vahy = os.path.join(koren, 'weights', 'yolox_m.onnx')
    try: J = json.load(open(ve('rohy.json'), encoding='utf-8')); video = J['video']; cas = float(J['cas']); np.float64(J['roh']).reshape(4, 2)
    except (OSError, ValueError, KeyError, TypeError): raise Chyba('Chybí rohy kurtu, označ je znovu.')
    for c, veta in ((video, f'Video {video} nejde najít.'), (vahy, 'Chybí soubor weights/yolox_m.onnx.')):
        if not os.path.exists(c): raise Chyba(veta)
    if not shutil.which('ffmpeg'): raise Chyba('Na počítači není nainstalovaný program ffmpeg.')
    os.environ['ZABER'] = ve('rohy.json')                                  # výřezy se odvodí z rohů, vidí to i procesy, které počítají pohyb kamery
    import ball_motion, identita, motion, players, skoky, udalosti, yolox; from zaber import JADRA, nacti; pozadi(JADRA)
    c = cv2.VideoCapture(video); fps = c.get(cv2.CAP_PROP_FPS); k = krok(fps); celkem = max(1, int(c.get(cv2.CAP_PROP_FRAME_COUNT)) // k); c.release()
    ref = subprocess.run(FF + ['-ss', f'{max(0, cas - .9 / fps):.4f}', '-i', video, '-frames:v', '1'] + JPEG, stdout=subprocess.PIPE).stdout      # snímek, který byl v tom čase vidět
    if not ref: raise Chyba('Z videa nejde načíst snímek, na kterém jsou označené rohy.')
    SC = ball_motion.SC = nacti(ref).shape[0] / 720; naM = players.G @ np.diag([1/SC, 1/SC, 1]); cv2.setNumThreads(1); ses = yolox.session(vahy)
    H, Q, D, X, C = [], [], {}, {}, []; okno, zac, do = [], 0, 0; mic = None; t0 = time.time()      # okno = snímky od čísla zac, kandidáti na míč jsou spočítaní do čísla do
    with Pool(JADRA, motion.init, (ref,)) as p, ThreadPoolExecutor(1) as bok:
        for kus in snimky(video, k):
            a = len(H); M = p.map_async(motion.one, kus, 8)
            for i, b in enumerate(kus, a):
                im = nacti(b); D[i] = yolox.detect(ses, im); X[i] = {q[1:]: v for q in D[i] if q[0] == 0 and (v := identita.vzhled(im, q[1:])) is not None}
                if i % 25 == 0: h = min(1, i / celkem) * .95; stav(100 * h, (time.time() - t0) * (1 - h) / h / 60 if i >= KUS else None)
            r = M.get(); H += list(motion.dopln([H[-1] if H else np.eye(3)] + [q[0] for q in r])[0][1:]); Q += [q[1] for q in r]
            for i in range(a, len(H)): X[i] = {b: X[i][b] for _, b in players.na_kurtu(D[i], naM @ H[i], SC) if b in X[i]}      # vzhled jen u těch, kdo můžou být hráči
            if mic: C += mic.result()
            okno = okno + kus; n = max(do, len(H) - OKRAJ); mic = bok.submit(ball_motion.kandidati, okno, H[zac:], do - zac, n - zac)      # míč se hledá souběžně s dalším kusem
            z = max(0, n - OKRAJ); okno = okno[z - zac:]; zac, do = z, n
        if not H: raise Chyba('Ve videu není žádný obraz.')
        C += mic.result() + ball_motion.kandidati(okno, H[zac:], do - zac, len(H) - zac)
    stav(95, 5 * (time.time() - t0) / 95 / 60); H = np.array(H); np.savez(ve('motion.npz'), H=H, q=np.array(Q), start=0, ref=round(cas * fps / k), scale=SC); pickle.dump(D, open(ve('yolox.pkl'), 'wb'))
    ball_motion.draha(np.array(C, np.float64), H, 0, ve('ball.pkl'), ve('yolox.pkl'))
    R = players.run(ve('motion.npz'), ve('yolox.pkl'), os.devnull); R, _ = identita.oprav(R, {f: {j: X[f][b] for j, (b, _) in v.items() if b in X[f]} for f, v in R.items()}); uloz(ve('players_nid.pkl'), pickle.dumps(R))
    d = udalosti.vysledek(*map(ve, ('motion.npz', 'ball.pkl', 'players_nid.pkl'))); d.update(skoky=skoky.najdi(H, 0, SC, D, R), krok=k); stav(100, 0)      # krok = číslo snímku ve videu je krok × snimek
    uloz(ve('udalosti.json'), json.dumps(d, ensure_ascii=False, indent=1).encode())

if __name__ == '__main__':
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]): raise SystemExit('Použití: python src/zpracuj.py out/nove/<zápas>')
    for s in (sys.stdout, sys.stderr): s.reconfigure(encoding='utf-8', errors='replace')
    slozka = os.path.abspath(sys.argv[1]); zapis = lambda d: uloz(os.path.join(slozka, 'stav.json'), json.dumps(d, ensure_ascii=False).encode()); t = time.time()
    stav = lambda h, zbyva: zapis(dict(hotovo=int(h), zbyva=None if zbyva is None else math.ceil(zbyva)))
    try: stav(0, None); spocitej(slozka, stav); print(f'hotovo za {time.time() - t:.0f} s')
    except BaseException as e:
        traceback.print_exc(); zapis(dict(chyba=str(e) if isinstance(e, Chyba) else 'Výpočet se nepodařilo dokončit.')); sys.exit(1)
