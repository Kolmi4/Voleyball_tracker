"""Statistiky zápasu z výměn: tým, hráč, zdroje bodů, heatmapa a metry. Definice jsou v ZADANI.md.
Použití: statistiky.py udalosti.json players.pkl výstup.html [--strany 1234,5678|auto] [--jmena "A1=Petr,A2=Jan"]
Bez --strany týmy strany nemění; jinak snímky výměn, nebo auto podle počtu bodů. Jména A1-B2 platí pro rozestavení na začátku videa."""
import argparse, base64, cv2, html, json, numpy as np, os, pickle
from udalosti import FPS, vitezove
from skore import spocti
ID = ('A1', 'A2', 'B1', 'B2')
POL = ('podani', 'esa', 'podani_chyby', 'prijem', 'prijem_chyby', 'utok', 'utok_body', 'utok_chyby', 'smec', 'smec_body', 'smec_chyby', 'skoky', 'skoky_ok', 'doteky', 'jine_chyby')

def platne(r):
    """Doteky, které se počítají: (doteky, kolikátý dotek strany, čtyři doteky?). Čtvrtým dotekem výměna skončila, on ani nic po něm se nepočítá."""
    D, n, N = r['doteky'], 0, []
    for i, d in enumerate(D):                                              # podání se do tří nepočítá
        n = n + 1 if i and d['kdo'][0] == D[i-1]['kdo'][0] and not (r['podani'] and i == 1) else 1; N.append(n)
    c = next((i for i, m in enumerate(N) if m == 4 and r['bod'] and D[i]['kdo'][0] != r['bod']), None)
    return D[:c], N[:c], c is not None

def rozbor(r):
    """Jedna výměna: (seznam (půlka+číslo, položka), zdroj bodu, přelety). Hráči jsou označení podle půlky v době výměny."""
    D, w, A = list(r['doteky']), r['bod'], []; jine = {'A': 'B', 'B': 'A'}
    if not D or not w: return [(d['kdo'], 'doteky') for d in D], None, 0
    D, N, ctyri = platne(r)
    A += [(d['kdo'], 'doteky') for d in D]
    def utok(d, co=''): A.append((d['kdo'], 'utok' + co)); d['horem'] and A.append((d['kdo'], 'smec' + co))
    z = 1 if r['podani'] else 0; po = D[z:]; posl = D[-1]; p = posl['kdo'][0]
    if z:
        A.append((D[0]['kdo'], 'podani'))
        if po and po[0]['kdo'][0] != D[0]['kdo'][0]: A.append((po[0]['kdo'], 'prijem'))
    prelety = sum(a['kdo'][0] != b['kdo'][0] for a, b in zip(D, D[1:]))
    for i, (a, b) in enumerate(zip(D, D[1:])):
        if i >= z and a['kdo'][0] != b['kdo'][0]: utok(a)
    if ctyri: A.append((D[-1]['kdo'], 'jine_chyby')); return A, 'chyba', prelety      # chyba toho, kdo třetím dotekem nedostal míč přes síť
    if z and not po:
        if w == p: A.append((posl['kdo'], 'esa')); return A, 'eso', prelety + 1
        A.append((posl['kdo'], 'podani_chyby')); return A, 'chyba', prelety
    if w == p: utok(posl); utok(posl, '_body'); return A, 'utok', prelety + 1       # míč šel přes síť a soupeř ho už nezahrál
    if z and len(po) == 1: A.append((posl['kdo'], 'prijem_chyby')); A.append((D[0]['kdo'], 'esa')); return A, 'eso', prelety
    g = r.get('dopad'); venku = g is not None and (g[1] < 8) != (p == 'A') and min(g[0], 8 - g[0], g[1], 16 - g[1]) < abs(g[1] - 8)      # dopad v kurtu soupeře by byl bod: buď byl těsně v autu, nebo síť nepřeletěl, platí to bližší
    if N[len(D) - 1] >= 3 or venku: utok(posl); utok(posl, '_chyby'); return A, 'chyba', prelety + venku
    if N[len(D) - 1] == 1: utok_soupere = D[-2] if len(D) > 1 else None; A.extend([(utok_soupere['kdo'], 'utok_body')] + ([(utok_soupere['kdo'], 'smec_body')] if utok_soupere['horem'] else []) if utok_soupere else []); return A, 'utok', prelety
    A.append((posl['kdo'], 'jine_chyby')); return A, 'chyba', prelety      # pokažená nahrávka

def autor(A, zdroj):
    """Kdo rozhodl výměnu: (hráč, upřesnění chyby). Hráč je None, když ho program nezná."""
    co = {'eso': ('esa',), 'utok': ('utok_body',), 'chyba': ('podani_chyby', 'utok_chyby', 'jine_chyby')}.get(zdroj, ())
    k, c = next(((k, c) for k, c in A if c in co), (None, None)); t = [q for q, x in A if x == 'doteky'][-3:]
    typ = {'podani_chyby': 'podání', 'utok_chyby': 'útok', 'jine_chyby': 'třetí dotek nešel přes síť' if len(t) == 3 and len({q[0] for q in t}) == 1 else 'nahrávka'}.get(c)
    return k, typ

def skoky_vymeny(r, skoky, dalsi=None):
    """[(půlka+číslo, úspěšný)]. Úspěšný = po skoku výměna pokračovala dalším dotekem, nebo ji tým hned vyhrál. Hráč dopadne i chvíli po konci výměny."""
    out, D = [], platne(r)[0]
    for s in skoky:
        if not r['zacatek'] <= s['snimek'] <= min(r['konec'] + 45, (dalsi or 1e9) - 1): continue
        t = max((d['snimek'] for d in D if d['kdo'] == s['kdo'] and s['snimek'] - 45 <= d['snimek'] <= s['konec']), default=s['snimek'])      # dotek při skoku
        dal = any(d['snimek'] > t for d in D)
        if dal or r['bod']: out.append((s['kdo'], dal or r['bod'] == s['kdo'][0]))      # bez známého konce výměny se skok nepočítá
    return out

def osoba(k, otoceno):
    """Hráč podle rozestavení na začátku. Po výměně stran předpokládá stejné číslo ve dvojici."""
    return ('B' if k[0] == 'A' else 'A') + k[1] if otoceno else k

def polohy(PL, R):
    """Během výměn: vyhlazené polohy v metrech z pohledu vlastní půlky (y = vzdálenost od sítě) a uběhnuté metry."""
    out = {k: dict(xy=[], m=0., snimky=0, videt=0) for k in ID}; g = np.exp(-.5 * (np.arange(-12, 13) / 5) ** 2); g /= g.sum()
    for r in R:
        F = np.arange(r['zacatek'], r['konec'] + 1)
        for k in ID:
            o = out[osoba(k, r['otoceno'])]; f = np.array([q for q in F if k in PL.get(q, {})]); o['snimky'] += len(F); o['videt'] += len(f)
            if len(f) < 15: continue
            p = np.array([PL[q][k][1] for q in f]); t = np.arange(f[0], f[-1] + 1); near = np.abs(t[:, None] - f).min(1) <= 15      # krátký výpadek se dopočítá
            q = np.stack([np.interp(t, f, p[:, c]) for c in (0, 1)], 1); q = np.stack([np.convolve(np.pad(q[:, c], 12, 'edge'), g, 'valid') for c in (0, 1)], 1)
            d = np.linalg.norm(np.diff(q, axis=0), axis=1); ok = near[1:] & near[:-1] & (d < .35)                                     # rychleji než 10 m/s = přeskok
            o['m'] += float(d[ok].sum()); q = q[near]; o['xy'].append(np.stack([q[:, 0], 8 - q[:, 1]], 1) if k[0] == 'A' else np.stack([8 - q[:, 0], q[:, 1] - 8], 1))
    for o in out.values(): o['xy'] = np.concatenate(o['xy']) if o['xy'] else np.zeros((0, 2))
    return out

def misto(PL, k, f):
    """Kde hráč stál při doteku. Ve výskoku se nohy promítnou až o metry dál od kamery, pak platí poloha před odrazem nebo po dopadu."""
    m = lambda a, b: [np.median(p, 0)] if (p := [PL[i][k][1] for i in range(f + a, f + b) if k in PL.get(i, {})]) else []
    ted, okolo = m(-2, 3), m(-14, -9) + m(10, 15)
    return min([max(okolo, key=lambda q: q[1])] + ted, key=lambda q: q[1]) if ted and okolo else None

def rychlosti(PL, R):
    """{hráč: {'podani': [km/h], 'utok': [km/h]}}: průměrná vodorovná rychlost letu přes síť k dalšímu doteku nebo k viděnému dopadu.
    Do výměny uloží 'rychlost' úderu, který ji rozhodl: poslední přelet, pokud ho zahrál ten, kdo je u zdroje bodu."""
    out = {k: dict(podani=[], utok=[]) for k in ID}
    for r in R:
        D, g = platne(r)[0], r['dopad']; K = [(d['snimek'], misto(PL, d['kdo'], d['snimek']), d['kdo'][0]) for d in D]; r['rychlost'] = None
        if r['prelety'] > sum(a[2] != b[2] for a, b in zip(K, K[1:])):
            p = 'B' if K[-1][2] == 'A' else 'A'; K.append((r['konec'], g if g and g[1] >= 0 and (g[1] < 8) == (p == 'A') else None, p))      # y < 0: míč zmizel za čárou u kamery, dopad není vidět
        for i, (a, b) in enumerate(zip(K, K[1:])):
            if a[2] == b[2]: continue
            k, v = osoba(D[i]['kdo'], r['otoceno']), None
            if b[0] > a[0] and a[1] is not None and b[1] is not None:
                v = round(float(np.hypot(b[1][0] - a[1][0], b[1][1] - a[1][1]) / (b[0] - a[0]) * FPS * 3.6), 1); out[k]['utok' if i or not r['podani'] else 'podani'].append(v)
            r['rychlost'] = v if k == r['autor'] else None
    return out

def heatmapa(xy, sit_dole=False, s=30):
    """Vlastní půlka 8x8 m s metrem navíc po stranách a dvěma vzadu, síť nahoře, nebo otočené se sítí dole. PNG v base64."""
    H = np.histogram2d(xy[:, 1], xy[:, 0], bins=(11 * s // 5, 10 * s // 5), range=((-1, 10), (-1, 9)))[0].astype(np.float32); H = cv2.GaussianBlur(H, (0, 0), 2.4)
    H = cv2.resize(H, (10 * s, 11 * s), interpolation=cv2.INTER_CUBIC); a = np.clip(H / (H.max() + 1e-9), 0, 1)[..., None] ** .6
    im = np.full((11 * s, 10 * s, 3), (196, 222, 238), np.float32); c = np.float32([40, 60, 215]) * a + np.float32([60, 170, 245]) * (1 - a); im = (im * (1 - a) + c * a).astype(np.uint8)
    cv2.rectangle(im, (s, s), (9 * s, 9 * s), (120, 90, 50), 2); cv2.line(im, (s // 2, s), (10 * s - s // 2, s), (60, 40, 20), 5)
    im = im[s:].copy()                                                     # okraj obrázku = síť, aby na sebe půlky navázaly
    if sit_dole: im = cv2.rotate(im, cv2.ROTATE_180)
    return base64.b64encode(cv2.imencode('.png', im)[1]).decode()

def statistiky(V, strany=(), skoky=(), **pravidla):
    R, z = spocti(V, vitezove, strany, **pravidla); H = {k: dict.fromkeys(POL, 0) for k in ID}
    T = [dict(body=0, prijem_vymen=0, sideout=0, podani_vymen=0, breakpoint=0, utok=0, eso=0, chyba=0, serie=0, vedeni=0) for _ in (0, 1)]; serie, minuly = 0, None
    for r, n in zip(R, R[1:] + [None]):
        r['skoky'] = skoky_vymeny(r, skoky, n and n['zacatek'])
        for k, ok in r['skoky']: H[osoba(k, r['otoceno'])]['skoky'] += 1; H[osoba(k, r['otoceno'])]['skoky_ok'] += ok
        A, r['zdroj'], r['prelety'] = rozbor(r); r['delka'] = (r['konec'] - r['zacatek']) / FPS; w = r['vitez']
        k, r['chyba'] = autor(A, r['zdroj']); r['autor'] = k and osoba(k, r['otoceno'])
        for k, co in A: H[osoba(k, r['otoceno'])][co] += 1
        if w is None: continue
        T[w]['body'] += 1; T[w][r['zdroj']] += 1; serie = serie + 1 if w == minuly else 1; minuly = w; T[w]['serie'] = max(T[w]['serie'], serie)
        T[w]['vedeni'] = max(T[w]['vedeni'], r['skore'][w] - r['skore'][1-w])
        if r['podava'] is not None:
            p = r['podava']; T[p]['podani_vymen'] += 1; T[1-p]['prijem_vymen'] += 1
            if w == p: T[p]['breakpoint'] += 1
            else: T[1-p]['sideout'] += 1
    return dict(vymeny=R, hraci=H, tymy=T, sety=z.sety, skore=z.skore)

def podil(a, b): return f'{a/b:.0%} ({a}/{b})'.replace('%', ' %') if b else '–'

def stranka(s, pol, ry, J, nazev):
    e = html.escape; T, H = s['tymy'], s['hraci']; tym = [f'{J["A1"]} a {J["A2"]}', f'{J["B1"]} a {J["B2"]}']; b = [t['body'] for t in T]
    sk = ' , '.join(f'{x}:{y}' for x, y in s['sety']) + (' , ' if s['sety'] and any(s['skore']) else '') + (f'{s["skore"][0]}:{s["skore"][1]}' if any(s['skore']) or not s['sety'] else '')
    radky = [('Side-out', [podil(t['sideout'], t['prijem_vymen']) for t in T]), ('Break point', [podil(t['breakpoint'], t['podani_vymen']) for t in T]), ('Body z útoku', [t['utok'] for t in T]),
             ('Esa', [t['eso'] for t in T]), ('Body z chyb soupeře', [t['chyba'] for t in T]), ('Nejdelší série bodů', [t['serie'] for t in T]), ('Největší vedení', [t['vedeni'] for t in T])]
    tt = ''.join(f'<tr><th scope="row">{n}</th>' + ''.join(f'<td>{v}</td>' for v in vs) + '</tr>' for n, vs in radky)
    ht = ''.join(f'<tr><th scope="row">{e(J[k])}</th>' + ''.join(f'<td>{H[k][c]}</td>' for c in POL[:8]) + f'<td>{podil(H[k]["utok_body"], H[k]["utok"])}</td>' + ''.join(f'<td>{H[k][c]}</td>' for c in POL[8:11]) +
                 f'<td>{podil(H[k]["smec_body"], H[k]["smec"])}</td><td>{podil(H[k]["skoky_ok"], H[k]["skoky"])}</td><td>{pol[k]["m"]:.0f} m</td></tr>' for k in ID)
    G = [('Podání', ('Počet', 'Esa', 'Chyby')), ('Příjem', ('Počet', 'Chyby')), ('Útok', ('Počet', 'Body', 'Chyby', 'Úspěšnost')), ('z toho smeče', ('Počet', 'Body', 'Chyby', 'Úspěšnost')), ('Skoky', ('Úspěšné',)), ('Pohyb', ('Naběháno',))]
    sk_col = ''.join(f'<colgroup span="{len(c)}"></colgroup>' for _, c in G); sk_nad = ''.join(f'<th colspan="{len(c)}" scope="colgroup">{n}</th>' for n, c in G); sk_pod = ''.join(f'<th scope="col">{x}</th>' for _, c in G for x in c)
    celkem = lambda h: (h['doteky'], h['esa'] + h['utok_body'], h['podani_chyby'] + h['prijem_chyby'] + h['utok_chyby'] + h['jine_chyby'])
    ct = ''.join(f'<tr><th scope="row">{e(J[k])}</th>' + ''.join(f'<td>{x}</td>' for x in celkem(H[k])) + '</tr>' for k in ID)
    kmh = lambda v: f'<td>{len(v)}</td>' + (f'<td>{np.mean(v):.0f} km/h</td><td>{max(v):.0f} km/h</td>' if v else '<td>–</td><td>–</td>')
    rt = ''.join(f'<tr><th scope="row">{e(J[k])}</th>{kmh(ry[k]["podani"])}{kmh(ry[k]["utok"])}</tr>' for k in ID)
    Z = {'utok': 'útok', 'eso': 'eso', 'chyba': 'chyba', None: '?'}; cas = lambda f: '{}:{:02d}'.format(*divmod(round(f / FPS), 60))
    zdroj = lambda r: Z[r['zdroj']] + (f' {e(J[r["autor"]])}' if r['autor'] else '') + (f' ({r["chyba"]})' if r['chyba'] else '') + (f' · {r["rychlost"]:.0f} km/h' if r['rychlost'] else '')
    vt = ''.join(f'<tr><td>{i}</td><td>{cas(r["zacatek"])}</td><td>{e(J[osoba(r["podani"], r["otoceno"])]) if r["podani"] else "?"}</td><td>{r["delka"]:.1f} s</td><td>{r["prelety"]}</td>'
                 f'<td>{"AB"[r["vitez"]] if r["vitez"] is not None else "neurčeno"}</td><td>{zdroj(r)}</td><td><b>{r["skore"][0]}:{r["skore"][1]}</b>{" · výměna stran" if r["zmena"] == "strany" else " · konec setu" if r["zmena"] else ""}</td></tr>' for i, r in enumerate(s['vymeny'], 1))
    def mapa(k):
        t = f'<figcaption><b>{e(J[k])}</b> · vidět {podil(pol[k]["videt"], pol[k]["snimky"]).split(" (")[0]} času ve hře</figcaption>'; o = f'<img alt="Heatmapa postavení: {e(J[k])}" src="data:image/png;base64,{heatmapa(pol[k]["xy"], k[0] == "A")}">'
        return f'<figure>{t + o if k[0] == "A" else o + t}</figure>'
    hm = ''.join(f'<div>{mapa("A" + n)}{mapa("B" + n)}</div>' for n in '12')
    R = s['vymeny']; d = np.mean([r['delka'] for r in R]) if R else 0; m = np.mean([r['prelety'] for r in R]) if R else 0
    return f'''<!DOCTYPE html><html lang="cs"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(nazev)}</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;margin:0;background:#f6f3ec;color:#1d2b33}}main{{max-width:1080px;margin:auto;padding:24px 16px 48px}}h1{{font-size:1.1rem;font-weight:600;margin:0}}h2{{font-size:1.15rem;margin:36px 0 8px}}
.s{{display:grid;grid-template-columns:1fr auto 1fr;gap:20px;align-items:center;background:#12384a;color:#fff;border-radius:10px;padding:22px;margin:12px 0}}.s b{{font-size:3rem;line-height:1;font-variant-numeric:tabular-nums}}.s span:last-child{{text-align:right}}
.w{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}th,td{{padding:7px 10px;border-bottom:1px solid #d9d2c3;text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}thead th{{font-size:.85rem;color:#52646e;vertical-align:bottom}}
.g colgroup+colgroup{{border-left:2px solid #d9d2c3}}.g thead tr:first-child th{{text-align:center;font-size:1rem;color:#1d2b33;border-bottom:0;padding-bottom:0}}
.h{{display:grid;grid-template-columns:1fr 1fr;gap:16px;max-width:640px}}figure{{margin:0}}img{{width:100%;display:block}}.h figure:first-child img{{border-radius:6px 6px 0 0}}.h figure:last-child img{{border-radius:0 0 6px 6px}}figcaption{{padding:6px 0}}p{{color:#52646e;max-width:70ch}}</style>
<main><h1>{e(nazev)}</h1><div class="s"><span>{e(tym[0])}</span><b>{sk}</b><span>{e(tym[1])}</span></div>
<p>{len(R)} výměn, průměrná délka {d:.1f} s, průměrně {m:.1f} přeletu přes síť.</p>
<h2>Týmy</h2><div class="w"><table><thead><tr><th></th><th>{e(tym[0])}</th><th>{e(tym[1])}</th></tr></thead><tbody>{tt}</tbody></table></div>
<h2>Hráči celkem</h2><div class="w"><table><thead><tr><th></th><th>Doteky</th><th>Body</th><th>Chyby</th></tr></thead><tbody>{ct}</tbody></table></div>
<p>Body jsou esa a body z útoku. Chyby jsou všechny dohromady, i třetí dotek, který nešel přes síť, a pokažená nahrávka, které v podrobné tabulce nejsou.</p>
<h2>Hráči podrobně</h2><div class="w"><table class="g"><colgroup><col></colgroup>{sk_col}<thead><tr><th></th>{sk_nad}</tr><tr><th></th>{sk_pod}</tr></thead><tbody>{ht}</tbody></table></div>
<h2>Rychlost míče</h2><div class="w"><table class="g"><colgroup><col></colgroup><colgroup span="3"></colgroup><colgroup span="3"></colgroup><thead><tr><th></th><th colspan="3" scope="colgroup">Podání</th><th colspan="3" scope="colgroup">Útok</th></tr><tr><th></th>{'<th scope="col">Změřeno</th><th scope="col">Průměr</th><th scope="col">Maximum</th>' * 2}</tr></thead><tbody>{rt}</tbody></table></div>
<p>Rychlost za celý let od úderu k dalšímu doteku nebo dopadu, takže je nižší než hned po úderu. Útok je každý míč poslaný přes síť, i ulitý. Údery, u kterých není vidět konec letu, se neměří.</p>
<h2>Postavení během výměn</h2><p>Hřiště shora: nahoře tým A, dole tým B, uprostřed síť. Počítá se jen čas od podání do konce výměny.</p><div class="h">{hm}</div>
<h2>Průběh</h2><div class="w"><table><thead><tr><th>#</th><th>Čas</th><th>Podání</th><th>Délka</th><th>Přelety</th><th>Bod</th><th>Zdroj</th><th>Skóre</th></tr></thead><tbody>{vt}</tbody></table></div></main></html>'''

if __name__ == '__main__':
    a = argparse.ArgumentParser(); [a.add_argument(n) for n in ('udalosti', 'players', 'vystup')]; a.add_argument('--strany'); a.add_argument('--jmena', default=''); a.add_argument('--nazev', default='Zápas'); ap, a = a, a.parse_args()
    jm = [x.split('=', 1) for x in a.jmena.split(',') if x]
    if any(len(x) < 2 or x[0] not in ID for x in jm): ap.error('--jmena má tvar A1=Petr,A2=Jan,B1=Karel,B2=Honza')
    J = {k: k for k in ID} | dict(jm); st = 'auto' if a.strany == 'auto' else [int(x) for x in (a.strany or '').split(',') if x]
    d = json.load(open(a.udalosti, encoding='utf-8')); s = statistiky(d['surove'], st, d.get('skoky', ())); PL = pickle.load(open(a.players, 'rb')); pol = polohy(PL, s['vymeny']); ry = rychlosti(PL, s['vymeny'])
    open(a.vystup, 'w', encoding='utf-8').write(stranka(s, pol, ry, J, a.nazev))
    json.dump({k: v for k, v in s.items()} | dict(jmena=J, metry={k: round(pol[k]['m'], 1) for k in ID}, rychlost=ry), open(os.path.splitext(a.vystup)[0] + '.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('sety', s['sety'], 'skóre', s['skore']); print(s['tymy']); [print(k, {c: v for c, v in s['hraci'][k].items() if v}, f"{pol[k]['m']:.0f} m, vidět {pol[k]['videt']}/{pol[k]['snimky']}", ry[k]) for k in ID]
