"""Ruční opravy skóre. Výpočet zůstává, jak byl, opravy jsou zvlášť v out/nove/<zápas>/opravy.json a použijí se, až když se skládá stránka.
Formát: [{"snimek": začátek výměny, "bod": "A", "B" nebo null = nepočítá se, "pridat": true = bod navíc hned za touhle výměnou}]"""
from skore import spocti
from statistiky import osoba, rozbor, statistiky
from udalosti import vitezove
JEDEN_SET = dict(sety=1, body=10 ** 6)      # hraje se na jeden set: počítají se všechny body videa a skóre se nikdy nevynuluje, ať se hraje do kolika chce
BLIZKO = 30      # snímků; o tolik se může začátek výměny posunout novým výpočtem, aby na ni oprava pořád platila

def zkontroluj(O, R):
    """Opravy z prohlížeče: jen známé výměny a body. Cokoli jiného je ValueError."""
    zname = {r['zacatek'] for r in R}
    if not isinstance(O, list) or len(O) > 1000: raise ValueError
    for o in O:
        if not isinstance(o, dict) or type(o.get('snimek')) is not int or o['snimek'] not in zname or o.get('bod') not in ('A', 'B') + (() if o.get('pridat') else (None,)): raise ValueError
    return [dict(snimek=o['snimek'], bod=o['bod'], **({'pridat': True} if o.get('pridat') else {})) for o in O]

def ktera(R, o):
    """Pořadí výměny, na kterou oprava platí, nebo None."""
    i = min(range(len(R)), key=lambda i: abs(R[i]['zacatek'] - o['snimek']), default=None)
    return i if i is not None and abs(R[i]['zacatek'] - o['snimek']) <= BLIZKO else None

def pouzij(R, O):
    """Do výměn s vítězi zapíše opravy. O vítězích ostatních výměn nic nemění."""
    R, pridat = [dict(r) for r in R], {}
    for o in O:
        if o.get('pridat'): pridat.setdefault(max((i for i, r in enumerate(R) if r['zacatek'] <= o['snimek'] + BLIZKO), default=-1), []).append(o['bod'])
        elif (i := ktera(R, o)) is not None and R[i]['bod'] != o['bod']: R[i].update(bod=o['bod'], bod_dopad=o['bod'], rucne='opraveno' if o['bod'] else 'nepočítá se')
    out = []
    for i in range(-1, len(R)):
        if i >= 0: out.append(R[i])
        # bod navíc leží až těsně před další výměnou, aby si nepřivlastnil skoky; jeden dotek dostane jen proto, že bod bez doteku statistiky neznají, a hned se zase odečte
        f = R[i+1]['zacatek'] - 1 if i + 1 < len(R) else 10 ** 9
        out += [dict(zacatek=f, konec=f, podani=None, podani_jiste=False, doteku=1, posledni=b + '1', doteky=[dict(snimek=f, kdo=b + '1', horem=False)], dopad=None, bod=b, bod_dopad=b, jistota=1., duvod='přidáno ručně', rucne='přidáno', po=i) for b in pridat.get(i, ())]
    return out

def opravene(surove, skoky, O):
    """(statistiky s opravami, statistiky z výpočtu, kolik oprav k výpočtu nesedí).
    Opravený bod platí pro skóre, série i side-out. Jak a kdo ho získal, se neví, takže se nikomu nepřičte jako útok, eso ani chyba."""
    puvodni = statistiky(surove, (), skoky, **JEDEN_SET); P = puvodni['vymeny']; [t.update(rucne=0) for t in puvodni['tymy']]
    if not O: return puvodni, puvodni, 0
    R, _ = spocti(surove, lambda *a: pouzij(vitezove(*a), O), **JEDEN_SET)
    s = statistiky([r | dict(podani_jiste=False, bod_dopad=None) for r in R], (), skoky, **JEDEN_SET); [t.update(rucne=0) for t in s['tymy']]      # vítězové už jsou daní, znovu se neodvozují
    for r in s['vymeny']:
        if not r.get('rucne'): continue
        navic = 'po' in r
        for k, co in rozbor(r)[0]:
            if navic or co == 'esa' or co.endswith(('_body', '_chyby')): s['hraci'][osoba(k, r['otoceno'])][co] -= 1
        if r['vitez'] is not None: t = s['tymy'][r['vitez']]; t[r['zdroj']] -= 1; t['rucne'] += 1
        r.update(zdroj=None, autor=None, chyba=None)
        if navic: q = P[r['po']] if r['po'] >= 0 else None; r.update(doteky=[], prelety=0, snimek=q['zacatek'] if q else 0, zacatek=q['konec'] + 1 if q else 0, konec=q['konec'] + 1 if q else 0)
        else: r['puvodni'] = P[ktera(P, dict(snimek=r['zacatek']))]
    return s, puvodni, sum(not o.get('pridat') and ktera(P, o) is None for o in O)
