# Handoff: automatické skóre a statistiky z beachvolejbalu

Stav k 23. 12. 2026: **fáze 0 je hotová** na 720p verzi IMG_8861 (výsledky a příkazy v `README.md`). Fáze 1 nezačala a čeká na schválení uživatelem. Vývoj se přesouvá z cloudu na uživatelovo Windows PC s NVIDIA GeForce GTX 1660.

## Stav lokální session (23. 12. 2026)

První úkol níže je hotový: postup běží na Windows přes `DmlExecutionProvider` (asi 60 ms na snímek) a v 1080p, výsledky jsou v `README.md`. Uživatel výsledky fáze 0 pro IMG_8861 i IMG_8862 schválil.
- IMG_8862 (druhá strana, ne proti slunci) vychází lépe: míč 98/103, samotný YOLOX 93/103. Doporučený záběr pro začátek fáze 1. Hodnoty pohledu kamery jsou v `src/zaber.py`.
- Videa v `data/raw` jsou 1920 × 1080, ale H.264 SDR (BT.709), ne HDR HLG. Převod do SDR proto nebyl potřeba.
- IMG_8861 má 1849 snímků a čísla značek sedí. 720p verze od uživatele není, kontrola shody běžela na zmenšeném 1080p: 132/148.
- Rozměry v kódu zůstaly v jednotkách 1280x720, skripty je násobí podle výšky snímku (`scale` v `motion.npz`). Seznam „Co je svázané s 720p“ je tím vyřešený.

**Fáze 1 začala** (větev `claude/faze-1`, uživatel ji schválil): doteky, hráči, podání, konec výměny a návrh bodu fungují na třech výměnách, viz `README.md`. Nezávislý test na IMG_8860 dopadl výrazně hůř (hráč 10/17, vítěz 3/7). Podle něj se opravila totožnost hráčů (`identita.py`), krátké výměny a vítěz podle dalšího podání: hráč 15/17, vítěz 7/7, ale už ne nezávisle. Skóre a statistiky počítá `statistiky.py`, zadání je v `ZADANI.md`. Další kroky: celý zápas ze záznamu, zrychlení, prostředí. Týmy strany nemění.

## První úkol v nové lokální session

1. **Repozitář:** pokud ještě není naklonovaný, `git clone -b claude/faze-0 https://github.com/Kolmi4/Voleyball_tracker.git` a pracovat v něm.
2. **Složky:** vytvořit `data/raw`, `data/frames`, `weights`, `out` (nejsou v gitu).
3. **Videa:** zeptat se uživatele, kde leží originály IMG_8860, IMG_8861 a IMG_8862, a zkopírovat je do `data/raw/`. Originály nepřesouvat ani neměnit. Zkontrolovat `ffprobe`, že jde opravdu o 1080p.
4. **Model:** stáhnout do `weights/` soubor `https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_m.onnx` (asi 101 MB, Apache-2.0).
5. **Prostředí:** Python 3.11–3.14 (64bit) ve virtuálním prostředí, pro češtinu ve výpisech nastavit `PYTHONUTF8=1`, FFmpeg v PATH, balíčky podle `README.md` (na Windows `onnxruntime-directml`). Neinstalovat zároveň `onnxruntime` a `onnxruntime-directml`, přepisují se.
6. **Ověření GPU:** `src/tracking/yolox.py` při startu vypíše, na čem běží. Čekáme `DmlExecutionProvider` nebo `CUDAExecutionProvider`. Kód pro GPU a Windows vznikl na Linuxu bez GPU, **na skutečných Windows ho nikdo nespustil**.
7. **Kontrola shody:** pokud má uživatel i 720p verzi `IMG_8861.mp4`, spustit postup z `README.md`. Má vyjít přibližně 129/148 u míče.
8. **Přechod na 1080p:** viz níže. Pak zopakovat vyhodnocení a výsledek ukázat uživateli.

Do fáze 1 nepokračovat, dokud ji uživatel neschválí.

### Co je svázané s 720p
- Ruční značky `data/labels/*.csv`: souřadnice násobit 1,5. Čísla snímků platí jen tehdy, když má originál stejné snímky; ověřit počet (720p verze má 1849) a několik snímků okem.
- Rohy kurtu `REFC` v `src/tracking/players.py` a síť `NET` v `src/overlay.py`: násobit 1,5 a zkontrolovat v překryvu.
- Pevné rozměry v pixelech: masky v `src/calibration/motion.py`, výřezy `TILES` v `src/tracking/yolox.py`, výřez, poloměry a prahy v `src/tracking/ball_motion.py`, tolerance zásahu 10 px v `src/evaluate.py`, velikost videa v `src/overlay.py`, výřez v `src/label_sheet.py`.
- Originály jsou HDR HLG s proměnlivou frekvencí: převést do SDR a zachovat původní časové značky.

## Cíl

Z videa zápasu automaticky počítat body, statistiky jednotlivých hráčů a statistiky celé hry. Konečný cíl je zpracování živě. Doporučený (uživatelem nepotvrzený) postup je začít zpracováním záznamu po zápase.

## Co víme z fáze 0

- **Míč:** kombinace více snímků a YOLOX našla 129/148 značek (bližší půlka 64/70, vzdálenější 65/78), samotný YOLOX 56/148. Na jiné výměně, na které se neladilo, 34/40.
- **Kde míč chybí:** při dotecích, v rukou a před tmavým pruhem za sítí. Doteky proto odvozovat ze změny směru letu.
- **Půlka u značek** je odhad podle velikosti míče, ne změřená hodnota.
- **Kalibrace** drží jen uvnitř výměny. Mezi výměnami se kamera posunula o tolik, že písek neseděl o 10–17 px. Každý úsek potřebuje vlastní referenční snímek a rohy.
- **Hráči:** v hlavním úseku rámeček ve 100 / 100 / 98 / 96 % snímků; správnost identit ověřena jen na několika snímcích. V kontrolní výměně vzdálenější hráči vypadávali víc (67 a 82 %, měřeno se starou kalibrací a před poslední opravou, znovu nezměřeno).
- **WASB** (volejbalový model, kód MIT) nebyl vyzkoušen: v cloudu bylo jeho stažení a načtení zablokováno. Formát `.pth` může při načtení spustit cizí kód. Použít jen po souhlasu uživatele.

## Prostředí a videa

- Beachvolejbal 2 na 2 v nafukovací hale, písek, červené páskové čáry, žlutě lemovaná síť. Standardní kurt 16 × 8 m, tento nikdo neměřil.
- V záběru jsou vedlejší kurty, lavičky a lidé mimo hru. Páska se v písku posouvá a místy je zasypaná.
- Hráči v černém na vzdálenější půlce splývají s modrým pruhem, zčásti je kryje síť a bližší spoluhráči.
- Uživatel má iPhone 17 Pro a stativ do 1,5 m. Druhý mobil a stativ nejsou potvrzené.

| Soubor | Délka | Pohled |
|---|---|---|
| IMG_8860 | 104,6 s | zpoza koncové čáry, strana A |
| IMG_8861 | 61,7 s | zpoza koncové čáry, strana A, v rohu chvílemi prst |
| IMG_8862 | 47,8 s | podle snímků z protější strany B |

Originály: 1920 × 1080, asi 30 fps, HDR HLG. Videa nejsou synchronizovaná, nepoužívat je pro test triangulace.

## Doporučené budoucí natáčení

- Dvě kamery proti sobě, každá za středem jedné koncové čáry a se záběrem na **celý kurt**.
- Pevný stativ, 1,5–2 m nebo výš, objektiv 0,5×.
- 4K, 50 fps, bez HDR, zamčené ostření a expozice, vypnutá stabilizace. Závěrka na začátek 1/100 s kvůli blikání zářivek, podle rozmazání míče případně kratší.
- Hlasité tlesknutí u sítě na začátku a na konci kvůli synchronizaci.
- Každý hráč jiné výrazné tričko, ne černé.

## Další fáze

- **Fáze 1, výměny a skóre z jedné kamery:** začátek a konec výměny, podání, přelet sítě, doteky. Návrh, kdo získal bod, s mírou jistoty; nejisté body potvrzuje člověk. Jednoduché rozhraní pro opravy, které se ukládají jako trénovací data.
- **Fáze 2, dvě kamery:** synchronizace podle tlesknutí a kontrola posunu hodin, kalibrace včetně zkreslení objektivu, 3D poloha míče, spojení identit hráčů.
- **Fáze 3, statistiky:** hráč (podání, esa, chyby, příjmy, nahrávky, útoky a úspěšnost, bloky, obrany) a zápas (průběh skóre, délka výměn, úspěšnost po příjmu a po vlastním podání).
- **Fáze 4, živý režim:** až když předchozí fáze fungují.

## Pravidla a omezení

- Skóre držet jako stavový automat oddělený od počítačového vidění a pokrýt testy. Výchozí, nastavitelné: sety do 21, třetí do 15, rozdíl 2 body, na 2 vítězné sety.
- Střídání stran po každých 7 bodech, ve třetím setu po 5. Tým nikdy neurčovat jen podle půlky.
- Homografie platí jen pro body na zemi (nohy, dopad), ne pro míč ve vzduchu.
- Těsné auty, teče a doteky bloku považovat za nejisté a nechat na ruční potvrzení.
- Události ukládat s časem, hráčem, polohou, jistotou a příznakem ruční opravy. Statistiky počítat z událostí. Na začátek stačí SQLite nebo JSON.
- Videa, snímky a váhy modelů neukládat do gitu. Repozitář je veřejný.
- Před použitím modelu nebo datasetu ověřit aktuální licenci.
- Trénovací a testovací data dělit podle výměn, ne náhodně po snímcích.

## Zjistit od uživatele

- Zda bude mít druhý mobil a stativ.
- Které statistiky jsou pro první verzi nejdůležitější.
- Vzdálenost od koncové čáry ke stěně haly.
