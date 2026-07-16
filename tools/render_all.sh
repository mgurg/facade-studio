#!/usr/bin/env bash
# Renderuje wszystkie kombinacje kolorystyczne (zestawy z data.js x okna x dachówki)
# na kopii roboczej w tools/. PNG lądują w tools/renders/.
#
# Użycie:
#   tools/render_all.sh                    # pełny przebieg (50 x 2 x 2 = 200 renderów)
#   tools/render_all.sh --quick            # szybki podgląd (33% rozdzielczości, 16 sampli)
#   tools/render_all.sh --only 0,5,16      # tylko wybrane zestawy
#   tools/render_all.sh --window nordic    # tylko jeden wariant okien
#   tools/render_all.sh --keep-tiles       # dach bez zmian (o połowę mniej kombinacji)
#
# Istniejące PNG są pomijane — przerwany przebieg wznawia się tym samym poleceniem.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BLEND="$DIR/House_3d Model_Environtment_Fix.blend"

[[ -f "$BLEND" ]] || { echo "Brak $BLEND" >&2; exit 1; }

exec blender -b "$BLEND" -P "$DIR/blender_apply_set.py" -- --all "$@"
