"""Události proti ručnímu zápisu. Dotek je nalezený, když se liší nejvýš o 6 snímků (0,2 s). Použití: evaluate_udalosti.py značky.csv události.json [výměny.csv]"""
import csv, json, sys

def paruj(T, E, D=6):
    """Dvojice značka-událost v časovém pořadí: nejdřív co nejvíc dvojic, pak co nejmenší rozdíl. Vrací (dvojice, nepoužité události)."""
    n, m = len(T), len(E); C = [[(0, 0)] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            d = abs(T[i][0] - E[j][0]); C[i][j] = max(C[i+1][j], C[i][j+1], (C[i+1][j+1][0] + 1, C[i+1][j+1][1] - d) if d <= D else (0, 0))
    i = j = 0; hit, free = [], []
    while i < n and j < m:
        if C[i][j] == C[i+1][j]: i += 1
        elif C[i][j] == C[i][j+1]: free.append(E[j]); j += 1
        else: hit.append((*T[i], *E[j])); i += 1; j += 1
    return hit, free + E[j:]

if __name__ == '__main__':
    T = [(int(r['frame']), r['player']) for r in csv.DictReader(open(sys.argv[1], encoding='utf-8')) if r['type'] != 'konec']
    E = [(e['snimek'], e['kdo'], e['jistota']) for e in json.load(open(sys.argv[2], encoding='utf-8'))['udalosti'] if e['kdo'] in ('A1', 'A2', 'B1', 'B2')]
    hit, free = paruj(T, E)
    side = sum(a[1][0] == a[3][0] for a in hit); who = sum(a[1] == a[3] for a in hit)
    tc = sum(a[1][0] != b[1][0] for a, b in zip(T, T[1:]))
    ec = [(a, b) for a, b in zip(hit, hit[1:]) if a[3][0] != b[3][0]]; ok = sum(a[1][0] != b[1][0] for a, b in ec)      # nenalezený dotek mezi nimi přelet nekazí
    print(f'doteky {len(hit)}/{len(T)}, navíc {len(free)} {[e[0] for e in free]}, správná strana {side}/{len(T)}, správný hráč {who}/{len(T)}, přelety sítě {ok}/{tc} (navíc {len(ec) - ok})')
    for f, p, g, q, c in hit:
        if p != q: print(f'   {f}: má být {p}, vyšlo {q} (jistota {c})')
    for f, p in T:
        if f not in [a[0] for a in hit]: print(f'   {f}: {p} nenalezen')
    V = json.load(open(sys.argv[2], encoding='utf-8'))['vymeny']
    print('navíc uvnitř výměn', [e[0] for e in free if any(r['zacatek'] <= e[0] <= r['konec'] for r in V)])
    if len(sys.argv) > 3:
        W = list(csv.DictReader(open(sys.argv[3], encoding='utf-8'))); used = []; n = d = s = 0
        for w in W:
            r = next((r for r in V if r['zacatek'] <= int(w['konec']) and r['konec'] >= int(w['zacatek']) and r not in used), None)
            if r: used.append(r); n += r['bod'] == w['bod']; d += r['bod_dopad'] == w['bod']; s += r['podani'] == w['podani']
            print(f"   výměna {w['zacatek']}: bod {w['bod']}, vyšlo {(r['bod'], r['jistota'], r['duvod']) if r else 'nenalezena'}")
        print(f'výměny {len(used)}/{len(W)}, falešné {len(V) - len(used)}, podávající {s}/{len(W)}, vítěz {n}/{len(W)} (jen z dopadu {d}/{len(W)})')
