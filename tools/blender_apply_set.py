# Nakłada zestaw kolorystyczny (SETS z data.js) na materiały modelu domu.
#
# Użycie:
#   blender -b "House.blend" -P tools/blender_apply_set.py -- --list
#   blender -b "House.blend" -P tools/blender_apply_set.py -- --set "Czerń nordycka"
#   blender -b "House.blend" -P tools/blender_apply_set.py -- --set 0 --window nordic --tiles e58
#   blender -b "House.blend" -P tools/blender_apply_set.py -- --set 5 --render
#
# Domyślnie zapisuje kopię house_<zestaw>[_<okna>][_<dachówka>].blend obok oryginału.
# --window euro|nordic i --tiles karat|e58 wybierają wariant okien/dachówki
# (bez flagi zostaje to, co jest włączone w pliku).
#
# Render obrazka:
#   --render                 renderuje PNG obok zapisanego .blend (GPU, jeśli jest)
# albo bezpośrednio z zapisanej kopii, ustawieniami sceny (kamera i światło są w pliku):
#   blender -b house_<zestaw>.blend -o "//house_<zestaw>_####" -F PNG -f 1

import argparse
import fnmatch
import json
import re
import sys
from pathlib import Path

import bpy

DATA_JS = Path(__file__).resolve().parent.parent / "data.js"

# Pliki bazowe (setup oświetlenia itp.) — nigdy nie nadpisywać
PROTECTED = ["House_3d Model_Environtment.blend"]

# Prefiks nazw plików wynikowych
OUT_PREFIX = "house"

# Warianty modelu: opcja CLI -> nazwy kolekcji do przełączenia hide_render
VARIANTS = {
    "window": {"euro": "WINDOWS EURO", "nordic": "WINDOWS NORDIC"},
    "tiles":  {"karat": "ROOF TILES_ERLUS_KARAT", "e58": "ROOF TILE_ERLUS E 58 SL"},
}

# Rola z zestawu -> wzorce nazw OBIEKTÓW (fnmatch). Kolor dostają wszystkie
# materiały tych obiektów (poza szkłem) — odporne na duplikaty typu "Terracota.001".
OBJECT_MAP = {
    "fac":  ["WALLS_CLADDING"],
    "det":  ["WALLS_CLADDING CORNER", "SOFFIT"],
    "win":  ["7. WINDOW*", "GLAZED OPENING*", "FASCIA", "GUTTER",
             "modular_metal_gutter*", "Plane.005"],
    "roof": ["ROOF*", "ERLUS*"],
    "door": ["door*"],
}

SKIP_MATERIALS = ["glass"]  # fragmenty nazw materiałów do pominięcia


def load_sets():
    text = DATA_JS.read_text(encoding="utf-8")
    m = re.search(r"const SETS = (\[.*?\]);", text, re.S)
    if not m:
        sys.exit(f"Nie znalazłem 'const SETS' w {DATA_JS}")
    return json.loads(m.group(1))


def hex_to_linear(hex_color):
    h = hex_color.lstrip("#")
    srgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb]


def find_node(tree, ntype):
    return next((n for n in tree.nodes if n.type == ntype), None)


def base_color_source(tree, bsdf):
    """Gniazdo wyjściowe podpięte do Base Color (lub None)."""
    for link in tree.links:
        if link.to_node == bsdf and link.to_socket.name == "Base Color":
            return link.from_socket
    return None


def tint_ramp(ramp_node, target):
    """Ustawia stopy ColorRamp na kolor docelowy +-10%: ciemniejszy stop
    dostaje 0.9x, jaśniejszy 1.1x. Dzięki temu kolor wynikowy trafia w cel
    niezależnie od jasności tekstury sterującej Fac, a subtelna
    zmienność (słoje, przetarcia) zostaje."""
    elements = ramp_node.color_ramp.elements
    vals = [max(el.color[:3]) for el in elements]
    v_min, v_max = min(vals), max(vals)
    for el, v in zip(elements, vals):
        t = 0.5 if v_max == v_min else (v - v_min) / (v_max - v_min)
        scale = 0.9 + 0.2 * t
        el.color = (min(target[0] * scale, 1.0), min(target[1] * scale, 1.0),
                    min(target[2] * scale, 1.0), el.color[3])


def insert_ramp(mat, bsdf, source_socket, target):
    """Wpina ColorRamp (czerń -> kolor docelowy) między teksturę a Base Color
    (idempotentnie) — tak samo jak natywne rampy w pozostałych materiałach."""
    tree = mat.node_tree
    node = tree.nodes.get("SET_RAMP")
    if node is None:
        node = tree.nodes.new("ShaderNodeValToRGB")
        node.name = node.label = "SET_RAMP"
        node.location = (bsdf.location.x - 280, bsdf.location.y + 150)
        tree.links.new(source_socket, node.inputs["Fac"])
        tree.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
    node.color_ramp.elements[0].color = (target[0] * 0.9, target[1] * 0.9, target[2] * 0.9, 1.0)
    node.color_ramp.elements[-1].color = (min(target[0] * 1.1, 1.0), min(target[1] * 1.1, 1.0),
                                          min(target[2] * 1.1, 1.0), 1.0)


def materials_for_role(patterns):
    """Unikalne materiały obiektów pasujących do wzorców (bez szkła)."""
    mats, seen = [], set()
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not any(fnmatch.fnmatch(obj.name, p) for p in patterns):
            continue
        for slot in obj.material_slots:
            mat = slot.material
            if mat is None or mat.name in seen:
                continue
            seen.add(mat.name)
            if any(word in mat.name.lower() for word in SKIP_MATERIALS):
                continue
            mats.append(mat)
    return mats


def apply_color(mat, hex_color):
    target = hex_to_linear(hex_color)
    mat_name = mat.name
    if not mat.use_nodes:
        mat.diffuse_color = (*target, 1.0)
        return
    tree = mat.node_tree
    bsdf = find_node(tree, "BSDF_PRINCIPLED")
    if bsdf is None:
        print(f"  ! pominięto: {mat_name!r} bez Principled BSDF")
        return
    source = base_color_source(tree, bsdf)
    if source is not None and source.node.type == "VALTORGB":
        tint_ramp(source.node, target)
        print(f"  {mat_name}: ColorRamp -> {hex_color}")
    elif source is not None:
        insert_ramp(mat, bsdf, source, target)
        print(f"  {mat_name}: wstawiono SET_RAMP -> {hex_color}")
    else:
        bsdf.inputs["Base Color"].default_value = (*target, 1.0)
        print(f"  {mat_name}: Base Color -> {hex_color}")


def choose_variant(kind, choice):
    """Włącza wybraną kolekcję wariantu, ukrywa pozostałe."""
    for key, col_name in VARIANTS[kind].items():
        col = bpy.data.collections.get(col_name)
        if col is None:
            print(f"  ! brak kolekcji {col_name!r}")
            continue
        col.hide_render = col.hide_viewport = (key != choice)
    print(f"{kind}: {choice}")


def render_png(out_path):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for dev_type in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = dev_type
            if prefs.get_devices_for_type(dev_type):
                for d in prefs.devices:
                    d.use = True
                bpy.context.scene.cycles.device = "GPU"
                print(f"render: GPU ({dev_type})")
                break
        except Exception:
            continue
    s = bpy.context.scene
    s.render.resolution_percentage = 100
    s.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"Render: {out_path}")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", dest="set_id", help="nazwa lub indeks zestawu")
    parser.add_argument("--list", action="store_true", help="wypisz zestawy")
    parser.add_argument("--inplace", action="store_true", help="nadpisz oryginalny plik")
    parser.add_argument("--window", choices=sorted(VARIANTS["window"]), help="wariant okien")
    parser.add_argument("--tiles", choices=sorted(VARIANTS["tiles"]), help="wariant dachówki")
    parser.add_argument("--render", action="store_true", help="wyrenderuj PNG obok pliku")
    args = parser.parse_args(argv)

    sets = load_sets()
    if args.list or not args.set_id:
        for i, s in enumerate(sets):
            print(f"{i:2d}. {s['name']}  ({s['tag']})")
        return

    if args.set_id.isdigit():
        chosen = sets[int(args.set_id)]
    else:
        chosen = next((s for s in sets if s["name"].lower() == args.set_id.lower()), None)
        if chosen is None:
            sys.exit(f"Nie ma zestawu {args.set_id!r} — użyj --list")

    print(f"Zestaw: {chosen['name']} ({chosen['tag']})")
    if args.window:
        choose_variant("window", args.window)
    if args.tiles:
        choose_variant("tiles", args.tiles)
    for role, patterns in OBJECT_MAP.items():
        entry = chosen.get(role)
        if not entry:
            continue
        print(f"{role}: {entry['name']} {entry.get('code', '')} {entry['c']}")
        mats = materials_for_role(patterns)
        if not mats:
            print(f"  ! brak obiektów/materiałów dla {patterns}")
        for mat in mats:
            apply_color(mat, entry["c"])

    if args.inplace:
        if Path(bpy.data.filepath).name in PROTECTED:
            sys.exit(f"{Path(bpy.data.filepath).name} to plik bazowy — nie nadpisuję. "
                     "Uruchom bez --inplace, zapiszę kopię.")
        bpy.ops.wm.save_mainfile()
        print(f"Zapisano: {bpy.data.filepath}")
        out = Path(bpy.data.filepath)
    else:
        src = Path(bpy.data.filepath)
        slug = re.sub(r"[^a-z0-9]+", "-", chosen["name"].lower()).strip("-")
        parts = [OUT_PREFIX, slug] + [v for v in (args.window, args.tiles) if v]
        out = src.with_name("_".join(parts) + ".blend")
        bpy.ops.wm.save_as_mainfile(filepath=str(out))
        print(f"Zapisano: {out}")

    if args.render:
        render_png(out.with_suffix(".png"))


main()
