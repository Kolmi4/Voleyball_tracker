"""Hráči přes všechny zápasy. Kdo je kdo, se pozná jen podle jména, které se zadalo u zápasu; program lidi nepoznává.
Čísla se berou z hotových zápasů, tady se jen rozdělí podle jmen. Sčítá je až stránka."""
import functools, json, numpy as np, pickle
from zapas import cely_zapas, maska, na_hriste, polohy, slapano, teplo

def klic(jmeno): return ' '.join(jmeno.split()).casefold()                 # „Petr“ a „petr “ je jeden člověk

@functools.lru_cache(256)
def drahy(udalosti, players, zmeneno):
    """{A1 až B2: (kde všude ve výměnách byl, jak při tom rozšlapal kurt)} za jeden zápas. Hráč je vždycky na dolní půlce."""
    PL = pickle.load(open(players, 'rb')); out = {}
    for r in json.load(open(udalosti, encoding='utf-8'))['surove']:
        for k, p in polohy(PL, [dict(zacatek=r['zacatek'], konec=r['konec'], otoceno=False)]).items():
            if len(p['xy']): q = na_hriste('B', p['xy']); o = out.setdefault(k, ([], [])); o[0].append(q); o[1].append(slapano({k: q}))
    return {k: (np.concatenate(Q), cely_zapas(M)) for k, (Q, M) in out.items()}

def lety(z, k):
    """Útoky a podání hráče: [druh, jak dopadly, odkud, kam], hráč dole a soupeř nahoře. Kam = další dotek nebo dopad, None = není vidět."""
    out = []; misto = lambda p: p and ([round(8 - p[0], 2), round(16 - p[1], 2)] if k[0] == 'A' else [p[0], p[1]])
    for r in z['vymeny']:
        if r['vitez'] is None: continue                                    # výměna bez vítěze se nepočítá ani ve statistikách
        U = [i for i, (kdo, (typ, _)) in enumerate(zip(r['kdo'], r['hodnoceni'])) if kdo == k and typ in ('útok', 'podání')]
        rozhodl = {'eso': 'podání', 'utok': 'útok'}.get(r['zdroj']) if r['autor'] == k else None; bod = max((i for i in U if r['hodnoceni'][i][0] == rozhodl), default=None)      # bod je z jeho posledního útoku
        for i in U:
            typ, jak = r['hodnoceni'][i]
            out.append([typ, 'bod' if i == bod else 'chyba' if jak == 'zkazeny' else 'hra' if jak else 'opraveno', misto(r['doteky'][i]), misto(r['doteky'][i+1] if i + 1 < len(r['doteky']) else r['dopad'])])
    return out

def hraci(Z, D):
    """(hráči se svými zápasy od nejstaršího, zápasy, kde někdo chybí). Z = {složka: data zápasu}, D = {složka: dráhy}."""
    H, chybi = {}, []
    for n, z in sorted(Z.items(), key=lambda x: (x[1]['cas'] or '', x[0])):
        J = {k: j for k, j in z['jmena'].items() if j != k}; K = [klic(j) for j in J.values()]; dva = {j for j in K if K.count(j) > 1}
        if len(J) < 4 or dva: chybi.append(dict(odkaz=f'/zapas/{n}', cas=z['cas'], nazev=z['nazev'], dva=[j for j in J.values() if klic(j) in dva][:1]))
        for k, j in J.items():
            if klic(j) in dva: continue                                    # dva stejná jména v jednom zápase nejde rozlišit
            t = 'AB'.index(k[0]); h = H.setdefault(klic(j), dict(zapasy=[], xy=[], M=[])); h['jmeno'] = j      # píše se tak, jak bylo zadané naposled
            h['zapasy'].append(dict(odkaz=f'/zapas/{n}', cas=z['cas'], nazev=z['nazev'], skore=[z['skore'][t], z['skore'][1-t]], s=J.get(k[0] + '21'[int(k[1]) - 1]), hrac=z['hraci'][k], metry=z['metry'][k], rychlost=z['rychlost'][k],
                                    vymen=sum(not r['pridany'] for r in z['vymeny']), lety=lety(z, k)))
            if k in D[n]: h['xy'].append(D[n][k][0]); h['M'].append(D[n][k][1])
    return [dict(jmeno=h['jmeno'], zapasy=h['zapasy'], teplo=teplo(np.concatenate(h['xy']))[0] if h['xy'] else None, slapano=maska(1 - np.prod([1 - m for m in h['M']], 0)) if h['M'] else None) for h in H.values()], chybi
