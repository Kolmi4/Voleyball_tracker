"""Výpočet zápasu na pozadí: spustí src/zpracuj.py jako samostatný program, který přežije i vypnutí stránky, a podle stav.json hlásí, jak je daleko.
Vedle rohy.json si ukládá vypocet.json (číslo programu a kdy vznikl) a vypocet.log s tím, co program vypsal."""
import ctypes, glob, json, os, subprocess, sys, time
from ctypes import wintypes

def vznik(pid):
    """Kdy program s tímhle číslem vznikl, None když neběží. Windows čísla používají znovu, takže samotné číslo může časem patřit cizímu programu."""
    k = ctypes.WinDLL('kernel32'); k.OpenProcess.restype = wintypes.HANDLE; k.WaitForSingleObject.argtypes = wintypes.HANDLE, wintypes.DWORD; k.CloseHandle.argtypes = wintypes.HANDLE,; k.GetProcessTimes.argtypes = wintypes.HANDLE, *[ctypes.c_void_p] * 4
    h = k.OpenProcess(0x101000, False, pid)                                # jen číst údaje a zjistit, jestli skončil
    if not h: return None
    try: t = (ctypes.c_uint64 * 4)(); return t[0] if k.WaitForSingleObject(h, 0) == 258 and k.GetProcessTimes(h, *(ctypes.byref(t, 8 * i) for i in range(4))) else None
    finally: k.CloseHandle(h)

def cti(cesta):
    """JSON ze souboru, {} když není. Výpočet ho průběžně nahrazuje, takže na chvilku nemusí jít otevřít."""
    for i in range(10):
        try:
            with open(cesta, encoding='utf-8') as f: return json.load(f)
        except FileNotFoundError: return {}
        except (PermissionError, ValueError): time.sleep(.05)
    return {}

def bezi(slozka):
    """Číslo programu, který zápas právě počítá, jinak None."""
    v = cti(os.path.join(slozka, 'vypocet.json')); return v['pid'] if v and v['vznik'] and vznik(v['pid']) == v['vznik'] else None

def navaze(slozka):
    """Jestli má zápas hotové snímky, na které příští výpočet naváže. S novými rohy začne od začátku."""
    try: return os.path.getmtime(os.path.join(slozka, 'prubeh.pkl')) >= os.path.getmtime(os.path.join(slozka, 'rohy.json'))
    except FileNotFoundError: return False

def stav(slozka):
    """Kde je výpočet zápasu, který ještě nemá výsledky: ceka, bezi, chyba, nebo preruseno, když skončil bez výsledku i bez vysvětlení."""
    s = os.path.join(slozka, 'stav.json'); b = bezi(slozka); J = cti(s); zbyva = J.get('zbyva')
    if b and zbyva is not None: zbyva = max(1, zbyva - (time.time() - os.path.getmtime(s)) / 60)      # ke konci se soubor dlouho nemění, čas ale běží
    return dict(navaze=navaze(slozka), stav='bezi' if b else 'chyba' if 'chyba' in J else 'preruseno' if os.path.exists(os.path.join(slozka, 'vypocet.json')) else 'ceka', hotovo=J.get('hotovo', 0) if b else 0, zbyva=zbyva if b else None, chyba=J.get('chyba'))

def cekajici(koren):
    """Složky zápasů, které mají rohy kurtu, ale ještě ne výsledky."""
    return [s for r in sorted(glob.glob(os.path.join(glob.escape(koren), 'out', 'nove', '*', 'rohy.json'))) if not os.path.exists(os.path.join(s := os.path.dirname(r), 'udalosti.json'))]

def zapomen(slozka):
    for n in ('stav.json', 'stav.json.tmp', 'vypocet.json'):
        try: os.remove(os.path.join(slozka, n))
        except FileNotFoundError: pass

def spust(koren, slozka):
    """Spustí výpočet přes mezikrok, který hned skončí. Výpočet tak není potomkem stránky a její vypnutí ho neukončí."""
    zapomen(slozka)
    if subprocess.run([sys.executable, os.path.abspath(__file__), 'odpoj', os.path.abspath(koren), os.path.abspath(slozka)], stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW).returncode: raise OSError('výpočet nejde spustit')

def odpoj(koren, slozka):
    """Prioritu a počet jader si výpočet omezí sám, okno konzole se neukáže."""
    with open(os.path.join(slozka, 'vypocet.log'), 'wb') as log:
        p = subprocess.Popen([sys.executable, os.path.abspath(__file__), 'hlidej', sys.executable, '-X', 'utf8', os.path.join('src', 'zpracuj.py'), slozka], cwd=koren, stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.IDLE_PRIORITY_CLASS)
    with open(os.path.join(slozka, 'vypocet.json'), 'w') as f: json.dump(dict(pid=p.pid, vznik=vznik(p.pid)), f)

def zastav(slozka):
    """Ukončí výpočet i se vším, co spustil. Hotové snímky zůstanou v prubeh.pkl a příště na ně naváže."""
    if pid := bezi(slozka):
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        for i in range(50):
            if not bezi(slozka): break
            time.sleep(.1)
        else: raise OSError('výpočet nejde ukončit')
    if not os.path.exists(os.path.join(slozka, 'udalosti.json')): zapomen(slozka)

if __name__ == '__main__':
    if sys.argv[1] == 'odpoj': sys.exit(odpoj(*sys.argv[2:]))
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)             # počítač při výpočtu neusne, obrazovka zhasnout smí; platí jen do konce tohohle programu
    sys.exit(subprocess.call(sys.argv[2:]))
