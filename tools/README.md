# Rendering elewacji — Blender

Skrypty nakładają zestawy kolorystyczne z `data.js` na model domu i renderują PNG.
Pracują na kopii roboczej `tools/House_3d Model_Environtment_Fix.blend` (200 MB, poza
gitem) — wersji masterfile'a z porządkami z `docs/blender-model-fixes.md` (materiały
nazwane rolami `FAC_`/`DET_`/`WIN_`/`ROOF_`/`DOOR_`/`TRIM_`, rozdzielone ramki okien
od rynien, wyczyszczone duplikaty). Skrypt mapuje kolory wprost po tych nazwach
materiałów, więc wymaga tego pliku (starszy master nie jest już wspierany).

Wymagania: `blender` w `PATH` (testowane na 4.5 LTS), model w `tools/`.

## Wszystkie kombinacje (50 zestawów × 2 okna × 2 dachówki = 200 PNG)

Rendery lądują w `tools/renders/`, nazwy plików: `house_<nr>_<zestaw>_<okna>_<dachówka>.png`.
Istniejące PNG są pomijane — przerwany przebieg wznawiasz tym samym poleceniem.

```bash
tools/render_all.sh
```

Szybki podgląd całości (33% rozdzielczości, 16 sampli):

```bash
tools/render_all.sh --quick
```

## Tryb „realism"

Flaga `--realism` (działa z każdym wywołaniem) podbija realizm bez wydłużania renderu:
AgX zamiast Standard, exposure +0.5 i lampa słoneczna z przodu-prawej kadru
(azymut +120°, elewacja 50°, energia 5 — dobrane tak, żeby nie desaturować dachówki).
Plik bazowy pozostaje bez zmian — wszystko nakładane jest w locie.

```bash
tools/render_all.sh --realism
```

Nie mieszaj renderów z flagą i bez niej w jednym katalogu: wznawianie pomija istniejące
PNG, więc katalog byłby mieszanką dwóch stylów. Przed pełnym przebiegiem wyczyść
`tools/renders/` albo użyj osobnego `--out-dir`.

## Prawdziwe słońce — analiza cieni

Osobny tryb `--sun-real "RRRR-MM-DD GG:MM"`: jak `--realism`, ale słońce stoi
w prawdziwej pozycji astronomicznej nad działką dla podanego czasu lokalnego
(z obsługą czasu letniego). Nisko stojące słońce jest fizycznie osłabione
i ocieplone (ekstynkcja atmosferyczna), a niebo przyciemnione — poranki
i wieczory wychodzą ciemniejsze niż południe. Współrzędne działki (50.2223, 19.1489) i orientacja
modelu (przeszklona elewacja → 156°, ściana z drzwiami → 336°) są zaszyte
w skrypcie (`SITE_LAT`/`SITE_LON`/`MODEL_Y_BEARING`); data i godzina to parametr.

```bash
tools/render_all.sh --only 0 --window euro --keep-tiles --sun-real "2026-06-21 16:00"
```

Nazwy PNG dostają sufiks `sunRRRRMMDD-GGMM`, więc seria godzinowa nie nadpisuje się:

```bash
for h in 08 10 12 14 16 18; do
  tools/render_all.sh --only 0 --window euro --keep-tiles --quick \
    --sun-real "2026-06-21 $h:00"
done
```

Czas z słońcem pod horyzontem kończy się błędem; poniżej ~8° elewacji skrypt
ostrzega, że słońce zasłonią drzewa otaczające dom.

## Fizyczne niebo (`--sky`)

Dodatkowa flaga do `--realism` / `--sun-real` (sama nie działa): podmienia
pochmurne HDRI na proceduralne niebo Nishita sprzężone z pozycją słońca —
błękit w dzień, złoto-różowy horyzont przy niskim słońcu, spójny kolor odbić
w szybach. Znika za to leśna panorama z HDRI w tle (drzewa-geometria zostają).
Nazwy plików dostają sufiks `sky`.

```bash
tools/render_all.sh --only 0 --sun-real "2026-06-21 19:00" --sky
```

## Realistyczny trawnik (`--grass`)

Dodatkowa flaga (działa z każdym trybem, także samodzielnie): koryguje materiał
trawnika — ciemniejszy i bardziej nasycony diffuse z nieregularnymi łatami,
matowa powierzchnia zamiast błędnie wpiętej mapy połysku — oraz dosiewa źdźbła
3D (kępki instancjonowane Geometry Nodes), gęściej w pobliżu kamery, z pominięciem
ścieżek i tarasu. Rozmieszczenie jest deterministyczne (stały seed), więc wznawianie
przebiegu nie zmienia trawy między renderami. Nazwy plików dostają sufiks `grass`.

```bash
tools/render_all.sh --only 0 --sun-real "2026-06-21 12:43" --sky --grass
```

## Wybrane zestawy / warianty

Lista zestawów z numerami:

```bash
blender -b "tools/House_3d Model_Environtment_Fix.blend" -P tools/blender_apply_set.py -- --list
```

Tylko wybrane zestawy (indeksy lub nazwy po przecinku), nadal wszystkie 4 warianty:

```bash
tools/render_all.sh --only 0,5,16
```

Zawężenie wariantów — np. tylko okna nordyckie i dachówka Karat (1 render na zestaw):

```bash
tools/render_all.sh --window nordic --tiles karat
```

Dach bez zmian (zostaje wariant włączony w pliku) — o połowę mniej podobnych obrazków,
działa też z `--quick`:

```bash
tools/render_all.sh --keep-tiles
```

```bash
tools/render_all.sh --keep-tiles --quick
```

Inny katalog wyjściowy:

```bash
tools/render_all.sh --out-dir /tmp/renders_test --quick
```

## Cała paleta Jotun Demidekk (`--palette`)

Renderuje wszystkie 72 kolory palety elewacyjnej (`const DATA` w `data.js`) na
ścianie, przy stałym zestawie bazowym dla dachu, okien, detali i drzwi
(`--base`, indeks lub nazwa, domyślnie zestaw 0). Nazwy plików:
`house_pal_<kod>_<nazwa>_<okna>[_<dachówka>].png`; wznawianie działa jak w pełnym
przebiegu. Flagi `--quick`, `--realism`/`--sun-real`, `--sky`, `--grass`,
`--window`, `--tiles`, `--keep-tiles` działają normalnie, a `--only` zawęża
po kodach lub nazwach kolorów.

```bash
tools/render_all.sh --palette --window euro --keep-tiles
tools/render_all.sh --palette --base "Czerń nordycka" --only 1453,10292 --quick
```

## Pojedynczy zestaw — zapis kopii .blend (+ opcjonalny render)

Zapisuje `house_<zestaw>[_<okna>][_<dachówka>].blend` obok pliku bazowego;
z flagą `--render` dodatkowo renderuje PNG:

```bash
blender -b "tools/House_3d Model_Environtment_Fix.blend" -P tools/blender_apply_set.py -- --set "Czerń nordycka" --window nordic --tiles e58 --render
```

## Sprzątanie

Usunięcie wszystkich renderów (pełny przebieg zacznie od zera):

```bash
rm -rf tools/renders/
```

Usunięcie wygenerowanych kopii .blend (plik bazowy `House_3d Model_Environtment_Fix.blend` zostaje):

```bash
rm -f tools/house_*.blend
```

## Uwagi

- Render używa GPU (OptiX/CUDA/HIP/oneAPI), jeśli jest dostępne; inaczej CPU.
- Kamera, światło i ustawienia renderu pochodzą ze sceny w pliku .blend.
- Plik bazowy jest chroniony przed nadpisaniem (`--inplace` na nim odmówi zapisu).
- Warianty: okna `euro` / `nordic`, dachówka `karat` (Erlus Karat) / `e58` (Erlus E 58 SL).
