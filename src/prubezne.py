"""Průběžné výsledky rozpracovaného zápasu. zpracuj.py zapisuje hotové snímky do prubeh.pkl, tenhle program je vedle něj čte a vyhodnocuje do prubeh.json.
prubeh.json má tvar jako udalosti.json a navíc do = po který snímek je vyhodnocený. Výměna v něm je, až když určitě skončila; jejího vítěze ještě může změnit další podání.
Ze stejného prubeh.pkl naváže přerušený výpočet. Program spouští i ukončuje zpracuj.py, parametr je složka zápasu."""
import json, os, pickle, sys, threading, time
KLID, DOPAD = 120, 30      # tolik snímků po konci výměny už do ní nic nepřibude: ztracený míč na ni navazuje do 60 a dráha míče se ustálí do 64; po viditelném dopadu výměna nepokračuje a stačí počkat míň

def pis(f, z): b = pickle.dumps(z); f.write(len(b).to_bytes(8, 'little') + b); f.flush()

def zaznamy(f):
    """Celé záznamy od současného místa. Soubor pak stojí za posledním z nich, takže nedopsaný jde přečíst příště nebo přepsat."""
    while True:
        m = f.tell(); n = int.from_bytes(f.read(8), 'little'); b = f.read(n)
        if not n or len(b) < n: f.seek(m); return
        yield pickle.loads(b)

def otevri(cesta, hlava):
    """Soubor k doplňování a záznamy, které v něm už jsou. Když je z jiných rohů, videa nebo modelu, začne se nový.
    shortcut: po změně samotného výpočtu naváže na snímky spočítané starým, až to bude vadit, dát do hlavy verzi."""
    f = open(cesta, 'r+b' if os.path.exists(cesta) else 'w+b'); Z = list(zaznamy(f))
    if Z[:1] != [hlava]: f.seek(0); Z = [hlava]; f.truncate(); pis(f, hlava)
    f.truncate(); return f, Z[1:]

def hotove(d, n):
    """Vynechá poslední výměnu, dokud do ní ještě může něco přibýt. Její podání ale už určuje vítěze té předchozí."""
    U = d['surove']; S = U if not U or U[-1]['konec'] + (DOPAD if U[-1]['dopad'] else KLID) <= n else U[:-1]; V = [r for r in d['vymeny'] if any(r['zacatek'] == s['zacatek'] for s in S)]
    return d | dict(vymeny=V, surove=S[:-1] + [r for r in V if r['zacatek'] == S[-1]['zacatek']])

class Prubeh:
    """Vyhodnocení, které roste se zápasem. Dráha míče se počítá jen na konci a sledování hráčů pokračuje, nové výměny se připojují k hotovým. Celý zápas (po 17 minutách asi 2,5 s) se počítá jen občas."""
    def __init__(self, SC): self.SC, self.H, self.Hz, self.C, self.D, self.R, self.X, self.B, self.stav, self.mic, self.cele = SC, [], [], [], [], {}, {}, {}, {}, 0, dict(udalosti=[], vymeny=[], surove=[], skoky=[])
    def pridej(self, z):
        from players import sleduj
        a = len(self.H); self.H += list(z['H']); self.Hz += list(z['Hz']); self.C += list(z['C']); self.D += z['D']; R = sleduj(z['Hz'], self.D, a, self.SC, self.stav); self.R |= R; self.konec = z['konec']
        self.X |= {f: {j: z['X'][f - a][b] for j, (b, _) in v.items() if b in z['X'][f - a]} for f, v in R.items()}
    def draha(self):
        """Dráha míče na nových snímcích, volá se jednou po jejich přidání."""
        import ball_motion, numpy as np; from zpracuj import DAL, ZPET
        ball_motion.SC = self.SC; n = len(self.H); od = max(0, self.mic - ZPET); B = ball_motion.polohy(np.array(self.C[od:]), self.H[od:], od, self.D)
        self.B = {f: v for f, v in self.B.items() if f < self.mic} | {f: v for f, v in B.items() if f >= self.mic}; self.mic = max(0, n - DAL)
    def hotove(self, R, od=0):
        """Výměny od snímku od."""
        import numpy as np, udalosti
        return hotove(udalosti.vysledek(dict(H=np.array(self.H[od:]), Hz=np.array(self.Hz[od:]), start=od, scale=self.SC), {f: v for f, v in self.B.items() if f >= od}, R), len(self.H) + KLID * self.konec)
    def dopln(self):
        """Výsledky s nově spočítanými posledními dvěma výměnami, nebo None, když se tím nic nezmění.
        shortcut: spoluhráči v nich můžou být prohození, než se vyhodnotí celý zápas; až bude stránka při výpočtu ukazovat hráče, převzít jména z minula."""
        V = self.cele['vymeny']; od = V[-2]['konec'] + 1 if len(V) > 1 else 0; d = self.hotove(self.R, od)
        d = self.cele | {k: [r for r in self.cele[k] if r[c] < od] + d[k] for k, c in (('udalosti', 'snimek'), ('vymeny', 'zacatek'), ('surove', 'zacatek'))} | dict(do=len(self.H)); q = lambda d: [(r['konec'], r['bod']) for r in d['vymeny']]
        if q(d) != q(self.cele): self.cele = d; return d
    def vyhodnot(self):
        """Výsledky celého zápasu i s opravou jmen a skoky."""
        import identita, numpy as np, skoky
        R, _ = identita.oprav(self.R, self.X); self.cele = self.hotove(R) | dict(skoky=skoky.najdi(np.array(self.Hz), 0, self.SC, self.D, R), do=len(self.H)); return self.cele

if __name__ == '__main__':
    slozka = sys.argv.pop(); from zpracuj import uloz; import ball_motion, cv2, identita, players, skoky, udalosti; cv2.setNumThreads(1)
    threading.Thread(target=lambda: (os.read(0, 1), os._exit(0)), daemon=True).start()      # skončí se zpracuj.py, i když ho něco shodí. Až po importech: numpy se při načítání ptá na vstup a na Windows by čekalo na konec čtení
    with open(os.path.join(slozka, 'prubeh.pkl'), 'rb') as f:
        hlava = next(zaznamy(f)); P = Prubeh(hlava['SC']); cele = 0; zapis = lambda d: d and uloz(os.path.join(slozka, 'prubeh.json'), json.dumps(d | dict(krok=hlava['krok'], rychle=hlava['rychle']), ensure_ascii=False).encode())
        while True:
            Z = list(zaznamy(f))
            for z in Z: P.pridej(z)
            if Z:
                P.draha(); zapis(P.dopln())
                if time.time() - cele > 20: zapis(P.vyhodnot()); cele = time.time()
            time.sleep(.2)
