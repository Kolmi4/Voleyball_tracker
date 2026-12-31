# Voleyball_tracker

Automatické skóre a statistiky z videa beachvolejbalu. Stav: fáze 0 (ověření).

## Nový zápas jedním příkazem
    python src/zpracuj.py out/nove/<zápas>            # přesně, 1 až 1,3 minuty na minutu záznamu
    python src/zpracuj.py out/nove/<zápas> --rychle   # menší model, stíhá skutečný čas s malou rezervou

Ve složce musí být `rohy.json`: `{"video": "celá cesta k videu", "cas": 15.35, "roh": [[144, 626], [1175, 614], [748, 365], [520, 367]]}`. Rohy jsou bližší levý, bližší pravý, vzdálenější pravý, vzdálenější levý, ve snímku vysokém 720, a platí pro obraz v čase `cas` (sekundy).
- Výřezy pro detektor, pro míč a masku hráčů si odvodí z rohů (`z_rohu` v `zaber.py`). Ručně zadané hodnoty v `ZABERY` platí dál pro jednotlivé skripty níže; místo jména záběru jde do `ZABER` dát i cestu k `rohy.json`.
- Snímky jdou z ffmpeg rovnou do paměti, na disk se nic dočasného neukládá.
- Průběh je v `stav.json`: `{"hotovo": 0-100, "zbyva": minuty nebo null}`, při chybě `{"chyba": "věta pro uživatele"}`. `udalosti.json` vznikne až úplně nakonec.
- Skóre během výpočtu je v `prubeh.json`: stejný tvar jako `udalosti.json`, navíc `do` = po který snímek je vyhodnocený. Zapisuje se, když se výměny změní, jinak asi jednou za 20 s. Při videu puštěném skutečnou rychlostí (IMG_8860 a konec 17minutového záznamu, `--rychle`) byl bod po viditelném dopadu zapsaný za 6 až 9 s, z toho 5 s se čeká na snímky po dopadu. Spoluhráči v posledních dvou výměnách můžou být do dalšího zápisu prohození. Když dopad vidět není, objeví se výměna později a `bod` je do dalšího podání `null`.
- Přerušený výpočet příště naváže z `prubeh.pkl`. Po dokončení se `prubeh.json` i `prubeh.pkl` smažou, po změně rohů nebo modelu se začne znovu.
- Umí 30, 60 a 120 snímků/s. Z rychlejšího videa bere každý druhý nebo čtvrtý, `krok` v `udalosti.json` říká kolikátý: číslo snímku ve videu = `krok` × `snimek`.
- Běží s nízkou prioritou a nejvýš na čtyřech jádrech (`JADRA` v `zaber.py`).

Srovnání s ručně zadanými hodnotami proti ručnímu zápisu:

| | IMG_8861 ručně | z rohů | IMG_8862 ručně | z rohů | IMG_8860 ručně | z rohů |
|---|---|---|---|---|---|---|
| Doteky | 22/22 | 22/22 | 16/16 | 16/16 | 15/17 | 15/17 |
| Správný hráč | 22/22 | 22/22 | 16/16 | 16/16 | 15/17 | 15/17 |
| Výměny a vítěz | 3/3 | 3/3 | 1/1 | 1/1 | 7/7 | 7/7 |
| Nalezený míč | 178/188 | 179/188 | 98/103 | 99/103 | bez zápisu | bez zápisu |

- Doteky navíc uvnitř výměn: na IMG_8860 tři ručně i z rohů, na IMG_8862 taky, na IMG_8861 žádný.
- Hráči se hledají na každém třetím snímku a míč detektorem jen tam, kde ho samotný pohyb nemá jistý (12 až 35 % snímků). Proti dřívější pomalé verzi se výsledek v tabulce nezhoršil.
- S `--rychle` sedí doteky i hráči 22/22, 16/16 a 13/17 (IMG_8861, 8862, 8860), vítězové všichni, míč 176/188 a 99/103. V `udalosti.json` je `rychle`, ať se pozná, čím se počítalo.
- Rohy posunuté náhodně o 1 až 2 body (12 pokusů na video): na IMG_8861 a IMG_8862 se nezměnilo nic, na IMG_8860 se třikrát spletl hráč u jednoho doteku. Výměny a vítězové drželi vždy.
- Násobky v `z_rohu` jsou ověřené jen na těchto třech videích, která jsou natočená ze stejné vzdálenosti. Při jiném postavení kamery výsledek zkontrolovat.

## Fáze 0: ověření na IMG_8861 (snímky 240-689, 15 s)
Kontext, stav a další kroky jsou v `HANDOFF.md`.

Závislosti: FFmpeg v PATH a `pip install opencv-python-headless numpy` plus jeden z balíčků:
`onnxruntime-directml` (Windows, GPU přes DirectML, stačí běžný ovladač), `onnxruntime-gpu` (NVIDIA CUDA) nebo `onnxruntime` (jen CPU).
Detektor si GPU vybere sám a vypíše, na čem běží. Váhy: `weights/yolox_m.onnx`, pro rychlý režim `weights/yolox_s.onnx` (YOLOX release 0.1.1rc0, Apache-2.0).
Složky `data/raw`, `data/frames`, `weights` a `out` je potřeba předem vytvořit.

    ffmpeg -i data/raw/IMG_8861.MOV -fps_mode passthrough -start_number 0 -qscale:v 2 data/frames/%05d.jpg
    python src/calibration/motion.py 240 689 out/motion.npz 460     # poslední číslo = referenční snímek úseku
    python src/tracking/yolox.py 240 689 out/yolox.pkl
    python src/tracking/ball_motion.py out/motion.npz out/ball_motion.pkl out/yolox.pkl
    python src/tracking/players.py
    python src/tracking/identita.py out/players.pkl out/players.pkl      # opraví prohozené spoluhráče podle oblečení
    python src/evaluate.py data/labels/ball_8861_240-689.csv out/yolox.pkl out/ball_motion.pkl
    python src/overlay.py 240 689 out/prekryv.mp4

Rohy kurtu v `zaber.py` platí jen pro referenční snímek 460. Jiný úsek potřebuje vlastní referenci i rohy.
Kontrolní výměna: `motion.py 1500 1739 out/motion_1500.npz 1620`, dál stejně s vlastními názvy výstupů.
Rozměry v kódu i značky míče (`data/labels/*.csv`, čísla snímků od 0) jsou v jednotkách 1280x720, skripty je přepočítají podle výšky snímku. Půlka = odhad podle velikosti míče.

### Výsledky na 1080p (Windows, GTX 1660; zásah = střed míče do 10 px v 1280x720)
| Úsek | YOLOX-m | Více snímků + YOLOX | totéž na 720p zmenšených z 1080p |
|---|---|---|---|
| Hlavní, bližší půlka | 37/70 | 65/70 | 64/70 |
| Hlavní, vzdálenější půlka | 33/78 | 71/78 | 68/78 |
| Kontrolní výměna (snímky 1500-1739, neladěno) | 18/40 | 38/40 | 38/40 |

### IMG_8862, pohled z druhé strany (1080p, snímky 730-1355, celá výměna, neladěno)
| Půlka | YOLOX-m | Více snímků + YOLOX |
|---|---|---|
| Bližší | 46/47 | 46/47 |
| Vzdálenější | 47/56 | 52/56 |

Rámeček hráče: bližší 100 a 100 %, vzdálenější 92 a 91 % snímků. Označení A = bližší půlka záběru, tedy opačný tým než u IMG_8861.
Rohy, síť a výřezy pro každý pohled jsou v `src/zaber.py`, přepíná je proměnná prostředí `ZABER=IMG_8862`. Referenční snímek je 1060.
Skripty se pouštějí ze složky `out/8862`, která má vlastní `data/frames`, `weights` a `out`, např. `python ../../src/tracking/yolox.py 730 1355 out/yolox.pkl`.

### Původní výsledky na 720p z cloudu
| Úsek | YOLOX-m | Více snímků + YOLOX |
|---|---|---|
| Hlavní, bližší půlka | 35/70 | 64/70 |
| Hlavní, vzdálenější půlka | 21/78 | 65/78 |
| Kontrolní výměna (snímky 1500-1739, neladěno) | 7/40 | 34/40 |

Míč chybí hlavně při dotecích a před tmavým pruhem za sítí. Kalibrace platí jen v rámci jedné výměny.
Videa, snímky a váhy modelů do gitu nepatří.

## Fáze 1: události výměny (první krok)
`src/udalosti.py` rozdělí dráhu míče na paraboly, zlomy bere jako doteky a hráče vybírá podle rukou, zdánlivého zrychlení míče a pravidel (3 doteky, nikdo dvakrát po sobě). Bod navrhne z dopadu a z toho, kdo podává příště.

    python src/udalosti.py motion.npz ball_motion.pkl players.pkl udalosti.json      # se správnou proměnnou ZABER
    python src/evaluate_udalosti.py data/labels/events_8862_0-1433.csv udalosti.json
    python src/overlay.py 0 1433 video.mp4 motion.npz players.pkl ball_motion.pkl udalosti.json

| Výměna | Doteky (do 0,2 s) | Správný hráč | Přelety sítě |
|---|---|---|---|
| IMG_8862, 730-1366 | 16/16 | 16/16 | 6/6 |
| IMG_8861, 240-689 | 12/12 | 12/12 | 4/4 |
| IMG_8861, 1500-1739 | 6/6 | 5/6 | 2/2, 1 navíc |

**Pozor:** pravidla pro výběr hráče se upravovala podle těchto výměn (před úpravami 30/34). Nezávislý test je níže.
Bod: jediná výměna s podáním i dopadem (IMG_8862) vyšla B. V obou úsecích IMG_8861 dopad není, bod zůstává neurčený.
Konec se hlásí až při jasném dopadu (snímek 1389), i když míč byl mrtvý už kolem 1361. Přelet sítě se odvozuje ze změny strany doteků.

### Nezávislý test: IMG_8860 (snímky 120-3135, sedm výměn, kód beze změny)
| | Výsledek |
|---|---|
| Doteky do 0,2 s | 15/17, navíc 17 (většinou mimo hru) |
| Správná strana / správný hráč | 14/17 / 10/17 |
| Přelety sítě | 5/9, navíc 2 |
| Vítěz výměny | 3/7 správně, 1 neurčený, 3 výměny nenalezené, žádný špatně |
| Falešné výměny | 2, z toho jedna s návrhem bodu (jistota 0,55) |

Hlavní příčiny: B1 a B2 se při pauze prohodili (3 z 5 špatných hráčů), výměna s jedním dotekem se zahazuje (podání do sítě), míč mimo výřez nebo ztracený v letu výměnu rozdělí, čtyři doteky a síť program nezná.
U výměn 137 a 2918 je vítěz správně, ale místo dopadu ne. Vítěz výměny jde ověřit podle toho, kdo podává příště.
IMG_8860 je tímto použité, další úpravy potřebují nové testovací video.

### Po opravách (IMG_8860 už není nezávislý test, úpravy vznikly podle něj)
| | IMG_8860 před | IMG_8860 po | Ostatní úseky po |
|---|---|---|---|
| Doteky do 0,2 s | 15/17 | 15/17 | 34/34 |
| Správný hráč | 10/17 | 15/17 | 33/34 |
| Přelety sítě (přísnější měření, viz níže) | 5/9, navíc 2 | 6/9, navíc 1 | 12/12, navíc 1 |
| Nalezené výměny / falešné | 4/7 / 2 | 7/7 / 0 | - |
| Vítěz výměny | 3/7 | 7/7, jen z dopadu 5/7 | - |

- `identita.py`: rozdíl vzhledu spoluhráčů se zjistí z celého videa, prohození se opraví zpětně. Kdyby byli oba oblečení stejně, nepomůže.
- `players.py`: jasně viditelný hráč se nezahazuje, i když je daleko od obou stop.
- Výměna začíná podáním (nadhoz a úder u koncové čáry), stačí jeden dotek, ztracený míč ji do 2 s nepřeruší, čtvrtý dotek je možný.
- Vítěz podle dalšího podání platí jen do 30 s.
- Zbývá: 16 doteků navíc na IMG_8860 (3 uvnitř výměn), 2 nenalezené doteky, poslední výměna videa nemá kontrolu dalším podáním.
- Testy pravidel: `python tests/test_vymeny.py`, neobvyklé vstupy: `python tests/test_vstupy.py`.
- Přelety se od revize kódu měří mírněji: nenalezený dotek mezi dvěma správnými už přelet nekazí. Stejný výstup na IMG_8860 pak dá 7/9, navíc 0.
- Slepý test na celém IMG_8861 (0–1848, zápis hotový před spuštěním, kód `b9a4acd`): doteky 22/22, hráč 21/22, výměny 3/3, podávající 3/3, vítěz 2/3. Nových je z toho jen 4 doteků a 1 celá výměna, ty byly správně všechny.
- Po opravách podle tohoto testu (už není nezávislý): hráč 22/22, vítěz 3/3, míč 139/148 místo 136/148. Dráha míče počítá s tím, že u kamery je v obraze rychlejší, a míč za koncovou čárou u kamery je aut.
- Pohyb kamery se počítá zvlášť podle zdi a podle písku. Dřív se řídil pozadím a koncová čára u kamery ujela (v IMG_8861 o 24 až 35 px z 720), teď na kontrolním snímku 1620 sedí do 2,2 px.
- Vzdálený jistý hráč se v `players.py` přiřazuje schválně levněji než výpadek. S dražší cenou vyjde na IMG_8860 hráč 14/17 a vítěz 6/7.

## Skóre a statistiky
    python src/skoky.py motion.npz yolox.pkl players.pkl udalosti.json      # nepovinné: skoky po míči
    python src/statistiky.py udalosti.json players.pkl zapas.html --jmena "A1=Petr,A2=Jan"      # se správnou proměnnou ZABER
    python tests/test_statistiky.py

`skore.py` drží body a sety, `statistiky.py` počítá podle definic v `ZADANI.md` a uloží stránku a JSON. Týmy strany nemění; kdyby ano, `--strany` se snímky výměn nebo `auto`.
- 40 náhodných umělých zápasů bez výměny stran a stejných 40 s ní: skóre i sety sedí přesně. Předpokládá se, že se našly všechny výměny.
- IMG_8860 proti ručnímu zápisu: skóre 4:3, zdroje bodů 7/7, přelety 7/7. Liší se příjem: chybí jeden u A1 (nenalezený dotek) a je navíc jeden u B2 (dotek, který z videa nejde potvrdit). Není to nezávislý test.
- Skoky: v průběhu výměn všech videí tři nálezy (8860 B1 a A1, 8861 A2), všechny skutečné. Dva neúspěšné, u A2 záznam končí dřív než výměna, proto se nepočítá. Úspěšný skok v záznamech zatím není, pravidlo je ověřené jen testem.
- Metry nemají s čím porovnat, ber je orientačně.
- Rychlost míče také ne. Na IMG_8861 a IMG_8860 vychází podání 32 až 45 km/h a útoky 10 až 40 km/h, vždy průměr za celý let.

## Žebříček a generátor týmů
Běží na internetu, aby u kurtu fungoval i s vypnutým počítačem: stránka na Vercelu, data v databázi Neon (Postgres).

    python api/index.py                    # zkouška na tomhle počítači, data jen v paměti
    node --test tests/test_zebricek.mjs    # rating a generátor
    python tests/test_zebricek.py          # ukládání, přihlášení a server

- `src/web/zebricek.js` počítá rating a sestavuje bloky, o stránce a uložení nic neví. Všechny konstanty jsou nahoře v `LADENI`.
- `src/web/zebricek.py` hlídá, co se smí uložit. Do databáze zapisuje jen `api/index.py` a vždycky přes tahle pravidla. Rating se neukládá, počítá se znovu ze všech zápasů.
- Každé uložení posílá číslo verze, ze které vycházelo. Když mezitím uložil někdo jiný, server změnu odmítne a stránka načte nová data.
- Každé uložení je v tabulce `zebricek` nový řádek a staré zůstávají, takže se dá vrátit, viz níže.
- Pole `zdroj` u zápasu je `manual` nebo `video`. Zápis z videa ještě není napojený.
- Bez hesla se ukáže jen zamčená obrazovka. Telefon si místo hesla pamatuje otisk v cookie, změna hesla odhlásí všechny. Dokud heslo není nastavené nebo má pod 16 znaků, je zavřeno pro každého.
- Jména, data, adresa ani heslo do gitu nepatří.

### Nasazení
1. Na [vercel.com](https://vercel.com) **Add New → Project** a vybrat tenhle repozitář. Nic se nenastavuje, vše je ve `vercel.json`. Každé sloučení do `main` se pak nasadí samo.
2. V projektu **Storage → Create Database → Neon**: oblast Frankfurt, tarif Free, předponu proměnných nechat prázdnou, připojit jen k prostředí Production. Proměnná `DATABASE_URL` se přidá sama a tabulka vznikne při prvním otevření.
3. Vymyslet heslo příkazem `python -c "import secrets; print(secrets.token_hex(12))"` a uložit ho v **Settings → Environment Variables** jako `ZEBRICEK_HESLO`, jen pro Production.
4. **Deployments → poslední nasazení → Redeploy**, teprve tím se proměnné projeví.
5. Partě poslat odkaz `https://ADRESA/zebricek#klic=HESLO`. Heslo za `#` prohlížeč na server v adrese neposílá a stránka ho z ní hned smaže.
6. Adresu bez hesla (`https://ADRESA/zebricek`) uložit na domácím počítači do `out/zebricek_adresa.txt`, aby na ni vedl odkaz Žebříček z ostatních stránek.

Změna hesla: přepsat `ZEBRICEK_HESLO`, znovu **Redeploy** a poslat nový odkaz.

### Vrácení starší verze a přenos dat
V Neonu v **SQL Editoru**. Verze a kdy vznikly: `select verze, ulozeno from zebricek order by verze desc limit 50`. Návrat ke stavu z verze 120 (nic se nesmaže, uloží se jako nejnovější):

    insert into zebricek (verze, data) select m, jsonb_set(data, '{verze}', to_jsonb(m)) from zebricek, (select max(verze) + 1 as m from zebricek) x where verze = 120;

Data ze starého souboru `out/zebricek.json` se do prázdné tabulky přenesou jednou, místo teček patří obsah souboru:

    insert into zebricek (verze, data) select (d->>'verze')::int, d from (select $json$...$json$::jsonb as d) x;
