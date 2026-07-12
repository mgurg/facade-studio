# facade-studio

Interaktywny symulator kolorystyki elewacji domu — pojedynczy plik HTML, bez zależności i bez backendu.

![screenshot](docs/screenshot.png)

## Funkcje

- **Paleta Jotun Demidekk** (72 kolory) — ściana, deski narożne/opaski i drzwi malowane z zachowaniem faktury desek (mieszanie `multiply` na neutralnej teksturze).
- **50 gotowych zestawów** kolorystycznych (dach + elewacja + opaski + stolarka + drzwi).
- **Dach** — dachówki Erlus (E 58 SL, Karat XXL) w oryginalnych kolorach; zestawy preferują wariant Karat XXL.
- **Stolarka okienna** — realne profile aluminiowe w 12 kolorach RAL.
- **Ulubione** — oznaczanie zestawów i kolorów gwiazdką, zapisywane lokalnie w `localStorage`.
- **Wymiary rzeczywiste** — scena odwzorowuje fasadę 400 × 280 cm (drzwi 100 × 203 cm, okno 120 × 120 cm z parapetem na 85 cm, fascia 40 cm).
- Faktura desek pionowa/pozioma, suwak oświetlenia, podgląd na żywo obok palety (sticky).

## Uruchomienie

Otwórz `index.html` w przeglądarce — to wszystko.

## Struktura

```
index.html          # markup + style
data.js             # dane: paleta Jotun, zestawy, dachówki, profile RAL
app.js              # logika aplikacji
facade/tex/         # tekstury: deski, fascia, drzwi, dachówki, profile okienne
facade/tex/win/_orig/  # oryginalne rendery okien (źródło do regeneracji szyby)
```

## Zastrzeżenia

Kolory są przybliżeniem (hex próbkowany z wachlarza) — rzeczywisty odcień zależy od podłoża, liczby warstw i światła; zawsze potwierdź na próbniku. Nazwy i materiały produktowe (Jotun, Erlus, RAL) należą do ich właścicieli i służą tu wyłącznie do wizualizacji.
