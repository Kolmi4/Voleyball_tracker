"""Stav zápasu: body, sety a výměna stran. Týmy 0 a 1; tým 0 začíná na půlce A (blíž kameře).
Třída Zapas mění strany podle pravidel (po 7 bodech, v rozhodujícím setu po 5, po setu); spocti() to používá jen s 'auto'."""

class Zapas:
    def __init__(self, sety=2, body=21, posledni=15):
        self.na_sety, self.body, self.posledni = sety, body, posledni
        self.skore, self.sety, self.otoceno, self.konec = [0, 0], [], False, False

    def vyhrane(self): return [sum(s[t] > s[1-t] for s in self.sety) for t in (0, 1)]
    def rozhodujici(self): return self.vyhrane() == [self.na_sety - 1] * 2 and self.na_sety > 1
    def tym(self, pulka): return int((pulka == 'B') != self.otoceno)
    def pulka(self, tym): return 'AB'[tym != self.otoceno]

    def meze(self): return (self.posledni, 5) if self.rozhodujici() else (self.body, 7)
    def ukonci(self, tym): m = self.skore[tym] + 1; return m >= self.meze()[0] and m - self.skore[1-tym] >= 2

    def bod(self, tym):
        """Přičte bod. Vrací 'strany', 'set', 'konec' nebo None."""
        if self.konec: return 'konec'
        hotovo, po = self.ukonci(tym), self.meze()[1]; self.skore[tym] += 1; a, b = self.skore
        if hotovo:
            self.sety.append(tuple(self.skore)); self.skore = [0, 0]; self.otoceno = not self.otoceno
            self.konec = max(self.vyhrane()) == self.na_sety; return 'konec' if self.konec else 'set'
        if (a + b) % po == 0: self.otoceno = not self.otoceno; return 'strany'

def spocti(V, vitezove, strany=(), **pravidla):
    """Projde výměny a doplní týmy a skóre. Strany se ve výchozím stavu nemění.
    strany = snímky, kdy si týmy strany vyměnily, nebo 'auto' podle počtu bodů.
    Vrací (výměny, zápas). Výměna bez vítěze se do skóre nepočítá a zůstane označená."""
    rucne = strany != 'auto'; S = sorted(strany) if rucne else []; setkonec = []
    for _ in range(200):                                                   # každý průchod najde nejvýš jednu další výměnu stran
        R, z, nove = [dict(r) for r in vitezove(V, S, setkonec)], Zapas(**pravidla), None; i = 0
        for r in R:
            if rucne:
                while i < len(S) and S[i] <= r['zacatek']: i += 1
                z.otoceno = bool(i % 2)
            r['otoceno'] = z.otoceno; r['set'] = len(z.sety) + 1; r['podava'] = z.tym(r['podani'][0]) if r['podani'] else None; f = r['konec'] + 1
            # po tomto bodu se mění strany bez ohledu na to, kdo ho získá: musí se to vědět dřív, než se vítěz určí z dalšího podání
            if not rucne and r['bod'] and not z.konec and (sum(z.skore) + 1) % z.meze()[1] == 0 and f not in S: S.append(f); S.sort(); nove = True; break
            if r['bod_dopad'] and z.ukonci(z.tym(r['bod_dopad'])): r['bod'] = r['bod_dopad']      # poslední bod setu: další podání už je nový set
            r['vitez'] = z.tym(r['bod']) if r['bod'] and not z.konec else None; co = z.bod(r['vitez']) if r['vitez'] is not None else None
            r['skore'] = z.sety[-1] if co in ('set', 'konec') else tuple(z.skore); r['zmena'] = None if rucne and co == 'strany' else co
            if co in ('set', 'konec') and f not in setkonec:
                setkonec.append(f); nove = True
                if not rucne and f not in S: S.append(f); S.sort()
                break
        if not nove: return R, z
    raise RuntimeError('výměny stran se neustálily')
