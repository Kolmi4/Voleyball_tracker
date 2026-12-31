"""Uložená data žebříčku: hráči, hrací dny a ručně zapsané zápasy. Tady se jen hlídá, co se smí uložit; rating a týmy počítá zebricek.js.
Každá změna dostane data a vrátí nová, do databáze je zapisuje až api/index.py. V gitu žádná data ani jména nejsou."""
from datetime import date

PRAZDNO = dict(verze=0, hraci=[], dny=[], zapasy=[])
ZMENENO = 'Mezitím to změnil někdo jiný. Zkontrolujte údaje a uložte je znovu.'

class Chyba(ValueError): """Věta pro uživatele."""
class Stare(Chyba): """Mezitím data změnil někdo jiný."""

def klic(jmeno): return ' '.join(jmeno.split()).casefold()                 # „Petr“ a „petr “ je jeden člověk
def cele(x, do): return type(x) is int and 0 <= x <= do                    # True a False nejsou čísla
def dalsi(X): return max((x['id'] for x in X), default=0) + 1

def sestava(D, J):
    """Dvě dvojice a kdo sedí. Každý smí být v zápase jen jednou."""
    a, b, sedi = (list(J[k]) for k in ('a', 'b', 'sedi')); V = a + b + sedi
    if len(a) != 2 or len(b) != 2 or len(sedi) > 2 or len(set(V)) != len(V) or not set(V) <= {h['id'] for h in D['hraci']}: raise Chyba('V zápase musí být čtyři různí hráči')
    return dict(a=a, b=b, sedi=sedi)

def hrac(D, J):
    """Přidá hráče nebo upraví toho s daným id."""
    jmeno = ' '.join(J['jmeno'].split())[:24]; kdo = J.get('id')
    if not jmeno: raise Chyba('Vyplňte jméno')
    if any(klic(h['jmeno']) == klic(jmeno) and h['id'] != kdo for h in D['hraci']): raise Chyba(f'{jmeno} už v seznamu je')
    if not (cele(J['vyhry'], 9999) and cele(J['prohry'], 9999)): raise Chyba('Výhry a prohry musí být celá čísla od nuly')
    if kdo is not None and kdo not in [h['id'] for h in D['hraci']]: raise Chyba('Tenhle hráč v seznamu není')
    h = dict(id=kdo or dalsi(D['hraci']), jmeno=jmeno, aktivni=bool(J['aktivni']), vyhry=J['vyhry'], prohry=J['prohry'])
    return D | dict(hraci=[h if x['id'] == kdo else x for x in D['hraci']] + ([] if kdo else [h]))

def den(D, J):
    """Uloží, kdo ten den hraje, a zápasy, které jsou na řadě. Odehrané zápasy se nemění."""
    datum = date.fromisoformat(J['datum']).isoformat(); P = list(J['pritomni'])
    if len(set(P)) != len(P) or not set(P) <= {h['id'] for h in D['hraci']} or len(J['blok']) > 5: raise Chyba('Hráče se nepovedlo uložit')
    d = dict(datum=datum, pritomni=P, blok=[sestava(D, z) for z in J['blok']])
    return D | dict(dny=[x for x in D['dny'] if x['datum'] != datum] + [d])

def zapas(D, J):
    """Zapíše odehraný zápas, nebo opraví ten s daným id. Zápas, který byl v bloku na řadě, z bloku zmizí."""
    s = sestava(D, J); A, B = J['skoreA'], J['skoreB']; zid = J.get('id')
    if not (cele(A, 99) and cele(B, 99)): raise Chyba('Skóre musí být celé číslo od 0 do 99')
    if A == B: raise Chyba('Remíza neplatí, jeden tým musí vyhrát')
    if zid is not None:
        if zid not in [z['id'] for z in D['zapasy']]: raise Chyba('Tenhle zápas už v seznamu není')
        return D | dict(zapasy=[z | s | dict(skoreA=A, skoreB=B) if z['id'] == zid else z for z in D['zapasy']])
    if J['zdroj'] not in ('manual', 'video'): raise Chyba('Neznámý zdroj zápasu')
    if J['den'] not in [d['datum'] for d in D['dny']]: raise Chyba('Nejdřív vyberte, kdo hraje')
    z = dict(id=dalsi(D['zapasy']), den=J['den'], poradi=max((z['poradi'] for z in D['zapasy'] if z['den'] == J['den']), default=0) + 1, **s, skoreA=A, skoreB=B, zdroj=J['zdroj'])
    return D | dict(zapasy=D['zapasy'] + [z], dny=[d | dict(blok=d['blok'][1:]) if d['datum'] == J['den'] and d['blok'][:1] == [s] else d for d in D['dny']])

def smazat(D, J): return D | dict(zapasy=[z for z in D['zapasy'] if z['id'] != J['id']])

ZMENY = dict(hrac=hrac, den=den, zapas=zapas, smazat=smazat)

def zmen(D, co, J):
    """Nová data po změně. J['verze'] říká, z čeho uživatel vycházel, aby si dva telefony nepřepsaly zápis nebo neuložily stejný zápas dvakrát."""
    if J['verze'] != D['verze']: raise Stare(ZMENENO)
    return ZMENY[co](D, J) | dict(verze=D['verze'] + 1)
