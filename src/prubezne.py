"""Průběžné výsledky rozpracovaného zápasu. zpracuj.py zapisuje hotové snímky do prubeh.pkl, tenhle program je vedle něj čte a vyhodnocuje do prubeh.json.
prubeh.json má tvar jako udalosti.json a navíc do = po který snímek je vyhodnocený. Výměna v něm je, až když určitě skončila; jejího vítěze ještě může změnit další podání.
Ze stejného prubeh.pkl naváže přerušený výpočet. Program spouští i ukončuje zpracuj.py, parametr je složka zápasu."""
import json, os, pickle, sys, threading, time
KLID = 120      # tolik snímků po konci výměny už do ní nic nepřibude: ztracený míč na ni navazuje do 60 a dráha míče se ustálí do 64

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
    U = d['surove']; S = U if not U or U[-1]['konec'] + KLID <= n else U[:-1]; V = [r for r in d['vymeny'] if any(r['zacatek'] == s['zacatek'] for s in S)]
    return d | dict(vymeny=V, surove=S[:-1] + [r for r in V if r['zacatek'] == S[-1]['zacatek']])

class Prubeh:
    """Vyhodnocení, které roste se zápasem. Dráha míče se počítá jen na konci, sledování hráčů pokračuje, zbytek je rychlý i pro celý zápas."""
    def __init__(self, SC): self.SC, self.H, self.Hz, self.C, self.D, self.R, self.X, self.B, self.stav, self.mic = SC, [], [], [], [], {}, {}, {}, {}, 0
    def pridej(self, z):
        from players import sleduj
        a = len(self.H); self.H += list(z['H']); self.Hz += list(z['Hz']); self.C += list(z['C']); self.D += z['D']; R = sleduj(z['Hz'], self.D, a, self.SC, self.stav); self.R |= R; self.konec = z['konec']
        self.X |= {f: {j: z['X'][f - a][b] for j, (b, _) in v.items() if b in z['X'][f - a]} for f, v in R.items()}
    def vyhodnot(self):
        import ball_motion, identita, numpy as np, skoky, udalosti; from zpracuj import DAL, ZPET
        ball_motion.SC = self.SC; n = len(self.H); od = max(0, self.mic - ZPET); B = ball_motion.polohy(np.array(self.C[od:]), self.H[od:], od, self.D)
        self.B = {f: v for f, v in self.B.items() if f < self.mic} | {f: v for f, v in B.items() if f >= self.mic}; self.mic = max(0, n - DAL)
        z = dict(H=np.array(self.H), Hz=np.array(self.Hz), start=0, scale=self.SC); R, _ = identita.oprav(self.R, self.X)
        return hotove(udalosti.vysledek(z, self.B, R), n + KLID * self.konec) | dict(skoky=skoky.najdi(z['Hz'], 0, self.SC, self.D, R), do=n)

if __name__ == '__main__':
    slozka = sys.argv.pop(); from zpracuj import uloz; import ball_motion, cv2, identita, players, skoky, udalosti; cv2.setNumThreads(1)
    threading.Thread(target=lambda: (os.read(0, 1), os._exit(0)), daemon=True).start()      # skončí se zpracuj.py, i když ho něco shodí. Až po importech: numpy se při načítání ptá na vstup a na Windows by čekalo na konec čtení
    with open(os.path.join(slozka, 'prubeh.pkl'), 'rb') as f:
        hlava = next(zaznamy(f)); P = Prubeh(hlava['SC'])
        while True:
            t = time.time(); Z = list(zaznamy(f))
            for z in Z: P.pridej(z)
            if Z: uloz(os.path.join(slozka, 'prubeh.json'), json.dumps(P.vyhodnot() | dict(krok=hlava['krok'], rychle=hlava['rychle']), ensure_ascii=False).encode())
            time.sleep(max(.5, 2 * (time.time() - t)))                         # nejvýš třetina jednoho jádra
