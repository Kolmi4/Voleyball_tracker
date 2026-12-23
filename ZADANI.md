# Zadání

Počítadlo skóre a statistik pro plážový volejbal 2 na 2 z jedné kamery za koncovou čarou. Není to rozhodčí: chyby se opravují samy podle toho, kdo podává. Další požadavky se můžou přidat.

## Co to má umět
Stav: **funguje** = v základu běží, ověřené jen na krátkých videích; **chybí** = není napsané.

| Požadavek | Stav | Spolehlivost, kterou čekám |
|---|---|---|
| Skóre, série bodů, největší vedení | funguje | dobrá |
| Side-out a break point v % | funguje | dobrá |
| Délka výměny, přelety sítě | v základu funguje | délka dobrá, přelety střední |
| Hráč celkem: doteky, body, chyby | funguje | střední |
| Podání: počet, esa, chyby | funguje | dobrá |
| Příjem: počet, chyby | funguje, když se najde dotek | střední |
| Útok: počet, body, chyby, úspěšnost | funguje | střední |
| Smeče: počet, body, chyby, úspěšnost | funguje | střední |
| Skoky po míči: počet, úspěšné | funguje, ověřené jen na třech skocích | střední |
| Zdroj bodu: útok, eso, chyba soupeře | funguje | střední |
| Heatmapa postavení jen během výměny | funguje | dobrá u bližšího týmu, horší do hloubky u vzdálenějšího |
| Naběhané metry | funguje, přesnost neověřená | orientační, chvění polohy se musí vyhladit |
| Statistiky hráčů přes více zápasů | chybí | po zápase se doplní, kdo byl A1 až B2 |
| Prostředí pro prohlížení | zatím jedna stránka na zápas | - |
| Živé skóre na notebooku | chybí | viz níže |

## Definice (potvrzené)
- **Eso:** podání dopadne do kurtu, nebo se ho soupeř dotkne a míč už nikdo nezahraje.
- **Chyba příjmu:** soupeřovo eso po doteku přijímajícího.
- **Útok:** poslední dotek týmu, po kterém jde míč přes síť, kromě podání. Patří sem i ulitá a volný míč.
- **Smeč:** útok horem, hráč hraje míč nad hlavou. Bagr a jiné údery spodem se nepočítají. Je to podmnožina útoků. Podle téhle definice sem patří i ulitá a míč poslaný přes síť prsty nad hlavou.
  Zkouška: míč výš než běžná výška hráče od nohou = horem. Na 28 dotecích posouzených od oka sedělo 25 (z 8 útoků 7), hranice je ale zvolená na stejných datech.
- **Bod z útoku:** po útoku soupeř míč už nevrátí. **Chyba útoku:** aut, síť nebo míč zablokovaný zpět na zem útočníka.
- **Bloky** se samostatně nepočítají (rozhodnutí uživatele).
- **Skok po míči:** hráč se při výměně vrhne za míčem a skončí na zemi, i na kolenou. **Úspěšný**, když výměna po něm pokračovala nebo ji tým hned vyhrál, jinak neúspěšný. Skok směrem ke kameře nebo od ní nemusí být poznat.
- **Celkem u hráče:** body = esa + body z útoku. Chyby = podání + příjem + útok + ostatní (třetí dotek nešel přes síť, pokažená nahrávka). Když tým potřebuje čtvrtý dotek, chybu má hráč, který hrál třetí. Čtvrtý dotek se nikomu nezapočítá. Neubráněný útok soupeře chyba není.
- **Úspěšnost útoku:** body ÷ všechny útoky.
- **Side-out:** vyhrané výměny při příjmu ÷ všechny příjmové výměny. **Break point:** totéž při vlastním podání.
- **Heatmapa a metry:** jen od podání do konce výměny.

## Pravidla počítání
- Vítěze výměny určí další podání. Dopad míče rozhoduje, jen když další podání není: hlavně poslední bod setu.
- Týmy si během zápasu strany nemění (rozhodnutí uživatele), ani mezi sety.
- Úplně přehlédnutá výměna posune skóre o bod. V prostředí proto bude tlačítko +1 / -1.

## Rychlost teď
Měřeno na stolním počítači s GTX 1660, IMG_8860 (100,6 s záznamu, 1080p, 30 snímků/s):

| Krok | Čas |
|---|---|
| Pohyb kamery | 20 min |
| Detekce hráčů a míče (běžela souběžně) | 4,5 min |
| Dráha míče | 7,5 min |
| Celkem | 28 min, asi 17× pomaleji než skutečný čas |

Výměny tvořily asi pětinu tohoto záznamu, takže na dopočítání zbývají pauzy.

## Postup
1. **Celý zápas ze záznamu:** zrychlit zpracování, skóre, statistiky, heatmapa. Dva zápasy: první na ladění, druhý jako nezávislý test.
2. **Prostředí:** přehled zápasu, hráči, jména, historie zápasů, oprava skóre.
3. **Zkouška živě nanečisto:** záznam se pouští rychlostí skutečného času, jako by šel z kamery.
4. **Živě z telefonu:** telefon posílá obraz přes internet do stolního počítače, ten počítá a notebook u kurtu ukazuje skóre a statistiky jako webovou stránku. Výsledek po každé výměně. Telefon zároveň nahrává plnou kvalitu a po zápase se statistiky přepočítají přesněji.

## Natáčení
- Stativ, během zápasu nehýbat a nezoomovat. Pevná kamera ušetří skoro celý výpočet pohybu kamery.
- V záběru celý kurt a místo za bližší koncovou čarou, aby byl vidět podávající.
- 1080p, aspoň 30 snímků/s (60 je pro míč lepší), celý zápas bez střihu.
- Zapsat si konečné skóre setů, slouží jako kontrola.

## Notebook u kurtu
AMD Radeon integrovaná v procesoru, 16 GB RAM. Na plné zpracování živě nejspíš nestačí (neměřeno), na zobrazení ano.
Záloha bez internetu: menší model přímo na notebooku, jen skóre a méně přesně, úplné statistiky po zápase doma.

## Otevřené
- Rychlost odesílání internetu u kurtu. Pro 1080p je potřeba zhruba 6-10 Mb/s, stabilně.
- Změřit na notebooku skutečnou rychlost menšího modelu.
