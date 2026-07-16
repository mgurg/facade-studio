# Nakłada zestaw kolorystyczny (SETS z data.js) na materiały modelu domu.
#
# Plik bazowy: House_3d Model_Environtment_Fix.blend — materiały nazwane rolami
# (FAC_cladding, DET_Corner, WIN_frame, ROOF_tiles, DOOR_panel, TRIM_gutter...),
# więc kolory nakładane są wprost po nazwach materiałów; dla starszych plików
# bez ról zostaje fallback po nazwach obiektów (OBJECT_MAP).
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
#
# Render wszystkich kombinacji (zestawy x okna x dachówki) w jednej sesji,
# bez zapisywania .blend — PNG lądują w --out-dir (domyślnie renders/ obok pliku):
#   blender -b "House_3d Model_Environtment_Fix.blend" -P tools/blender_apply_set.py -- --all
#   ... -- --all --only 0,5,16 --quick     # wybrane zestawy, szybki podgląd
# Istniejące PNG są pomijane, więc przerwany przebieg można po prostu wznowić.
#
# --realism (działa z --all i z --set) podbija realizm bez kosztu czasowego:
# AgX + exposure +0.5 + lampa Sun z przodu-prawej kadru (REALISM_SUN).
# Nie mieszać renderów z flagą i bez niej w jednym katalogu wyjściowym.
#
# --sun-real "RRRR-MM-DD GG:MM" — osobny tryb: to samo co --realism, ale słońce
# stoi w prawdziwej pozycji astronomicznej nad działką (SITE_LAT/SITE_LON,
# orientacja modelu MODEL_Y_BEARING) dla podanego czasu lokalnego (SITE_TZ).
# Niskie słońce jest atmosferycznie osłabione i ocieplone, a niebo (HDRI)
# przyciemnione — poranki i wieczory wychodzą ciemniejsze niż południe.
#
# --sky (dodatek do --realism / --sun-real) podmienia pochmurne HDRI na
# fizyczne niebo (Sky Texture/Nishita) sprzężone z pozycją słońca: błękit
# w dzień, złoty horyzont wieczorem. Nazwy plików dostają sufiks "sky".
#
# --palette renderuje całą paletę elewacyjną Jotun Demidekk (const DATA
# w data.js, 72 kolory) na stałym zestawie bazowym (--base, domyślnie 0);
# --only zawęża po kodach/nazwach kolorów, pliki: house_pal_<kod>_<nazwa>_...png
#   ... -- --palette --window euro --keep-tiles
#   ... -- --palette --base "Czerń nordycka" --only 1453,10292 --quick
#
# --grass naprawia prześwietlony trawnik: ciemniejszy/nasycony diffuse z łatami
# z Noise, matowy materiał (oryginał ma mapę połysku wpiętą w Roughness bez
# odwrócenia) oraz źdźbła 3D — kępki instancjonowane Geometry Nodes na punktach
# rozsianych raycastem po trawie (gęściej przy kamerze, omija ścieżki i taras).
# Działa z każdym trybem, nazwy plików dostają sufiks "grass".
# Nazwy plików dostają sufiks sunRRRRMMDD-GGMM, więc serie godzinowe do analizy
# cieni nie nadpisują się:
#   ... -- --all --only 0 --sun-real "2026-06-21 16:00"

import argparse
import fnmatch
import json
import math
import random
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import bpy
from mathutils import Vector

DATA_JS = Path(__file__).resolve().parent.parent / "data.js"

# Pliki bazowe (setup oświetlenia itp.) — nigdy nie nadpisywać
PROTECTED = ["House_3d Model_Environtment.blend",
             "House_3d Model_Environtment_Fix.blend"]

# Prefiks nazw plików wynikowych
OUT_PREFIX = "house"

# Działka i orientacja modelu (dla --sun-real)
SITE_LAT = 50.222323327990715
SITE_LON = 19.14887091885625
SITE_TZ = "Europe/Warsaw"
# Azymut osi +Y modelu w stopniach. Z namiarów elewacji: przeszklona ściana
# (normalna +X w modelu) patrzy na 156°, ściana z drzwiami (-X) na 336°.
MODEL_Y_BEARING = 66.0

# Siła tła dla --sky (Nishita); dobrana tak, by wypełnienie cieni było
# porównywalne z bazowym HDRI o sile 0.8
SKY_STRENGTH = 0.3

# Warianty modelu: opcja CLI -> nazwy kolekcji do przełączenia hide_render
VARIANTS = {
    "window": {"euro": "WINDOWS EURO", "nordic": "WINDOWS NORDIC"},
    "tiles":  {"karat": "ROOF TILES_ERLUS_KARAT", "e58": "ROOF TILE_ERLUS E 58 SL"},
}

# Rola z zestawu -> wzorce nazw MATERIAŁÓW (fnmatch). W pliku _Fix materiały
# są nazwane rolami, więc mapowanie jest wprost; fascia i rynny dostają kolor
# stolarki (jak dotychczas), mimo że modelarsko to osobne materiały.
MATERIAL_MAP = {
    "fac":  ["FAC_cladding"],
    "det":  ["DET_Corner", "DET_soffit"],
    "win":  ["WIN_frame", "TRIM_gutter", "DET_Fascia"],
    "roof": ["ROOF_tiles"],
    "door": ["DOOR_panel", "Aluminium Painting*"],
}

# Fallback dla starszych plików (materiały bez ról w nazwach): rola -> wzorce
# nazw OBIEKTÓW; kolor dostają wszystkie ich materiały poza szkłem — odporne
# na duplikaty typu "Terracota.001".
OBJECT_MAP = {
    "fac":  ["WALLS_CLADDING"],
    "det":  ["WALLS_CLADDING CORNER", "SOFFIT"],
    "win":  ["7. WINDOW*", "GLAZED OPENING*", "FASCIA", "GUTTER",
             "modular_metal_gutter*", "Plane.005"],
    "roof": ["ROOF*", "ERLUS*"],
    "door": ["door*"],
}

SKIP_MATERIALS = ["glass"]  # fragmenty nazw materiałów do pominięcia

# Mapy danych (roughness, normal, bump...) muszą mieć colorspace Non-Color;
# te słowa w nazwie pliku tekstury identyfikują je w tym modelu jednoznacznie.
DATA_MAP_KEYWORDS = ("roughness", "glossiness", "metallic", "specular",
                     "ambientocclusion", "_ao", "bump", "height", "normal", "smooth")


def load_sets():
    text = DATA_JS.read_text(encoding="utf-8")
    m = re.search(r"const SETS = (\[.*?\]);", text, re.S)
    if not m:
        sys.exit(f"Nie znalazłem 'const SETS' w {DATA_JS}")
    return json.loads(m.group(1))


def load_palette():
    """Paleta elewacyjna Jotun Demidekk (const DATA w data.js)."""
    text = DATA_JS.read_text(encoding="utf-8")
    m = re.search(r"const DATA = (\[.*?\]);", text, re.S)
    if not m:
        sys.exit(f"Nie znalazłem 'const DATA' w {DATA_JS}")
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


def materials_for_role(role):
    """Materiały roli: wprost po nazwach materiałów (MATERIAL_MAP), jeśli plik
    ma nazewnictwo rolami (sentinel FAC_cladding, plik _Fix); inaczej po
    obiektach (OBJECT_MAP, starsze pliki), bez szkła."""
    if bpy.data.materials.get("FAC_cladding") is not None:
        return [m for m in bpy.data.materials
                if any(fnmatch.fnmatch(m.name, p) for p in MATERIAL_MAP[role])]
    mats, seen = [], set()
    for obj in bpy.data.objects:
        if obj.type != "MESH" or not any(fnmatch.fnmatch(obj.name, p) for p in OBJECT_MAP[role]):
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


def fix_data_colorspaces():
    """Mapy danych zostawione jako sRGB przechodzą przez krzywą transferu
    i dają złe wartości — ustawia Non-Color (idempotentnie). W pliku _Fix
    dotyczy Stylized_Wood_Planks_ambientocclusion.jpg i painted_metal_bump.png."""
    for img in bpy.data.images:
        name = img.name.lower()
        if any(k in name for k in DATA_MAP_KEYWORDS) \
                and img.colorspace_settings.name != "Non-Color":
            img.colorspace_settings.name = "Non-Color"
            print(f"  colorspace: {img.name} -> Non-Color")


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


def _layer_collections(name):
    """Wpisy kolekcji o danej nazwie we wszystkich view layerach sceny."""
    found = []

    def walk(lc):
        if lc.collection.name == name:
            found.append(lc)
        for child in lc.children:
            walk(child)

    for vl in bpy.context.scene.view_layers:
        walk(vl.layer_collection)
    return found


def choose_variant(kind, choice):
    """Włącza wybraną kolekcję wariantu, ukrywa pozostałe. Wariant bywa
    wyłączony na dwa sposoby — hide_render na kolekcji (okna) albo exclude
    na view layerze (dachówka E58 w pliku _Fix) — więc ustawiamy oba."""
    for key, col_name in VARIANTS[kind].items():
        col = bpy.data.collections.get(col_name)
        if col is None:
            print(f"  ! brak kolekcji {col_name!r}")
            continue
        off = (key != choice)
        col.hide_render = col.hide_viewport = off
        for lc in _layer_collections(col_name):
            lc.exclude = off
    print(f"{kind}: {choice}")


def apply_look():
    """AgX + exposure +0.5 — filmowy rolloff świateł zamiast twardego clippingu."""
    s = bpy.context.scene
    s.view_settings.view_transform = "AgX"
    s.view_settings.look = "None"
    s.view_settings.exposure = 0.5


def place_sun(direction, energy=5.0, color=(1.0, 0.96, 0.9)):
    """Lampa REALISM_SUN świecąca wzdłuż podanego wektora (idempotentnie).
    Energia 5 dobrana na porównaniach: mocniejsze słońce desaturuje dachówkę,
    słabsze płaszczy światło."""
    s = bpy.context.scene
    sun = bpy.data.objects.get("REALISM_SUN")
    if sun is None:
        sun = bpy.data.objects.new("REALISM_SUN", bpy.data.lights.new("REALISM_SUN", type="SUN"))
        s.collection.objects.link(sun)
    sun.data.energy = energy
    sun.data.angle = math.radians(1.0)
    sun.data.color = color
    sun.rotation_mode = "QUATERNION"
    sun.rotation_quaternion = direction.to_track_quat("-Z", "Y")


def sun_direction(theta, elev_deg):
    """Wektor biegu promieni dla słońca stojącego pod kątem theta (radiany,
    zgodnie z zegarem od +Y modelu) i elewacją elev_deg."""
    el = math.radians(elev_deg)
    return Vector((-math.sin(theta) * math.cos(el),
                   -math.cos(theta) * math.cos(el),
                   -math.sin(el)))


def apply_sky(theta, elev_deg):
    """Podmienia tło HDRI na fizyczne niebo (Sky Texture / Nishita) sprzężone
    z pozycją słońca: błękit w dzień, złoto-różowy horyzont przy niskim słońcu.
    Tarcza wyłączona — światło kierunkowe daje lampa REALISM_SUN.
    Konwencja sun_rotation zweryfikowana empirycznie: 0 = +Y, rośnie ku +X,
    czyli dokładnie nasze theta."""
    world = bpy.context.scene.world
    tree = world.node_tree if world and world.use_nodes else None
    bg = next((n for n in tree.nodes if n.type == "BACKGROUND"), None) if tree else None
    if bg is None:
        print("  ! brak węzła Background w world — pomijam --sky")
        return
    sky = tree.nodes.get("SET_SKY")
    if sky is None:
        sky = tree.nodes.new("ShaderNodeTexSky")
        sky.name = sky.label = "SET_SKY"
        sky.location = (bg.location.x - 300, bg.location.y - 250)
    sky.sky_type = "NISHITA"
    sky.sun_disc = False
    sky.sun_elevation = math.radians(elev_deg)
    sky.sun_rotation = theta
    tree.links.new(sky.outputs["Color"], bg.inputs["Color"])  # odpina HDRI
    bg.inputs["Strength"].default_value = SKY_STRENGTH
    print(f"sky: Nishita, elewacja {elev_deg:.1f}°, siła {SKY_STRENGTH}")


def apply_realism(sky=False):
    """Słońce "studyjne" z przodu-prawej kadru: azymut +120° od osi kamery,
    elewacja 50° — kierunek dobrany pod kompozycję, nie pod astronomię."""
    apply_look()
    cam = bpy.context.scene.camera
    fwd = cam.matrix_world.to_quaternion() @ Vector((0.0, 0.0, -1.0))
    fwd.z = 0.0
    fwd.normalize()
    az = math.radians(120.0)
    h = Vector((fwd.x * math.cos(az) - fwd.y * math.sin(az),
                fwd.x * math.sin(az) + fwd.y * math.cos(az), 0.0))
    theta = math.atan2(-h.x, -h.y)  # kierunek KU słońcu, od +Y zgodnie z zegarem
    place_sun(sun_direction(theta, 50.0))
    if sky:
        apply_sky(theta, 50.0)
    print("realism: AgX, exposure +0.5, REALISM_SUN (azymut +120° od kamery, elewacja 50°)")


def parse_when(when):
    try:
        return datetime.strptime(when, "%Y-%m-%d %H:%M")
    except ValueError:
        sys.exit(f"Zły format {when!r} — oczekuję 'RRRR-MM-DD GG:MM', np. '2026-06-21 16:00'")


def solar_position(dt_utc):
    """Azymut (od północy, zgodnie z zegarem) i elewacja słońca w stopniach
    nad działką SITE_LAT/SITE_LON — algorytm NOAA (dokładność << 1°)."""
    lat, lon = SITE_LAT, SITE_LON
    jd = dt_utc.timestamp() / 86400.0 + 2440587.5
    jc = (jd - 2451545.0) / 36525.0
    gml = (280.46646 + jc * (36000.76983 + 0.0003032 * jc)) % 360
    gma = 357.52911 + jc * (35999.05029 - 0.0001537 * jc)
    ecc = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc)
    eqc = (math.sin(math.radians(gma)) * (1.914602 - jc * (0.004817 + 0.000014 * jc))
           + math.sin(math.radians(2 * gma)) * (0.019993 - 0.000101 * jc)
           + math.sin(math.radians(3 * gma)) * 0.000289)
    app_long = gml + eqc - 0.00569 - 0.00478 * math.sin(math.radians(125.04 - 1934.136 * jc))
    mob = 23 + (26 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60) / 60
    obl = mob + 0.00256 * math.cos(math.radians(125.04 - 1934.136 * jc))
    decl = math.degrees(math.asin(math.sin(math.radians(obl)) * math.sin(math.radians(app_long))))
    vy = math.tan(math.radians(obl / 2)) ** 2
    eqt = 4 * math.degrees(
        vy * math.sin(2 * math.radians(gml))
        - 2 * ecc * math.sin(math.radians(gma))
        + 4 * ecc * vy * math.sin(math.radians(gma)) * math.cos(2 * math.radians(gml))
        - 0.5 * vy * vy * math.sin(4 * math.radians(gml))
        - 1.25 * ecc * ecc * math.sin(2 * math.radians(gma)))
    utc_min = dt_utc.hour * 60 + dt_utc.minute + dt_utc.second / 60
    tst = (utc_min + eqt + 4 * lon) % 1440
    ha = tst / 4 - 180
    if ha < -180:
        ha += 360
    la, de, h = map(math.radians, (lat, decl, ha))
    zen = math.acos(math.sin(la) * math.sin(de) + math.cos(la) * math.cos(de) * math.cos(h))
    elev = 90 - math.degrees(zen)
    az = math.degrees(math.acos(
        (math.sin(la) * math.cos(zen) - math.sin(de)) / (math.cos(la) * math.sin(zen))))
    azimuth = (az + 180) % 360 if ha > 0 else (540 - az) % 360
    return azimuth, elev


def atmosphere(elev_deg):
    """Osłabienie i ocieplenie słońca przez atmosferę względem letniego południa
    (masa powietrzna wg Kastena-Younga, ekstynkcja osobno na kanał RGB).
    Zwraca (energia, kolor RGB) dla place_sun() oraz mnożnik jasności nieba."""
    am = 1.0 / (math.sin(math.radians(elev_deg))
                + 0.50572 * (elev_deg + 6.07995) ** -1.6364)
    d = am - 1.12  # odniesienie: górowanie letnie (elewacja 63°), gdzie zostaje energia 5
    t = [math.exp(-tau * d) for tau in (0.12, 0.20, 0.30)]  # R słabnie najwolniej
    raw = (1.0 * t[0], 0.96 * t[1], 0.9 * t[2])
    m = max(raw)
    sky = 0.25 + 0.75 * math.sqrt(max(math.sin(math.radians(elev_deg)), 0.0))
    return 5.0 * m, tuple(c / m for c in raw), sky


def dim_sky(factor):
    """Skaluje siłę tła świata (HDRI) — bazową wartość zapamiętuje w world,
    więc wielokrotne wywołania w jednej sesji się nie kumulują."""
    world = bpy.context.scene.world
    bg = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None) \
        if world and world.use_nodes else None
    if bg is None:
        print("  ! brak węzła Background w world — pomijam przyciemnienie nieba")
        return
    if "SUNREAL_BASE_STRENGTH" not in world:
        world["SUNREAL_BASE_STRENGTH"] = bg.inputs["Strength"].default_value
    bg.inputs["Strength"].default_value = world["SUNREAL_BASE_STRENGTH"] * factor


def apply_sun_real(when, sky=False):
    """Słońce w prawdziwej pozycji astronomicznej nad działką dla lokalnego
    czasu 'RRRR-MM-DD GG:MM' (strefa SITE_TZ, z obsługą czasu letniego).
    Nisko stojące słońce jest fizycznie słabsze i cieplejsze, niebo ciemniejsze;
    z sky=True tło robi Nishita (fizyczny kolor nieba) zamiast przyciemnianego HDRI."""
    local = parse_when(when).replace(tzinfo=ZoneInfo(SITE_TZ))
    az, elev = solar_position(local.astimezone(timezone.utc))
    if elev <= 0:
        sys.exit(f"{when}: słońce pod horyzontem (elewacja {elev:.1f}°) — nie ma czego renderować")
    if elev < 8:
        print(f"  ! elewacja {elev:.1f}° — tak nisko słońce zasłonią drzewa wokół domu")
    apply_look()
    energy, color, sky_factor = atmosphere(elev)
    theta = math.radians(az - MODEL_Y_BEARING)
    if sky:
        apply_sky(theta, elev)  # Nishita sam ściemnia i barwi niebo
    else:
        dim_sky(sky_factor)
    place_sun(sun_direction(theta, elev), energy=energy, color=color)
    print(f"sun-real: {when} ({SITE_TZ}) -> azymut {az:.1f}°, elewacja {elev:.1f}°; "
          f"energia {energy:.2f}, kolor ({color[0]:.2f}, {color[1]:.2f}, {color[2]:.2f}); "
          f"AgX, exposure +0.5")


def fix_grass_materials():
    """Korekta prześwietlonego trawnika (idempotentnie): przyciemniony i nasycony
    diffuse z "łatami" z Noise (zamiast jednolitego dywanu), pełny Roughness
    (oryginał ma mapę połysku wpiętą w Roughness bez odwrócenia), niski Specular."""
    for mat in bpy.data.materials:
        if "grass" not in mat.name.lower() or not mat.use_nodes:
            continue
        tree = mat.node_tree
        bsdf = find_node(tree, "BSDF_PRINCIPLED")
        if bsdf is None:
            continue
        hsv = tree.nodes.get("SET_GRASS_HSV")
        if hsv is None:
            src = base_color_source(tree, bsdf)
            if src is None:
                continue
            hsv = tree.nodes.new("ShaderNodeHueSaturation")
            hsv.name = hsv.label = "SET_GRASS_HSV"
            hsv.location = (bsdf.location.x - 250, bsdf.location.y + 300)
            noise = tree.nodes.new("ShaderNodeTexNoise")
            noise.name = "SET_GRASS_NOISE"
            noise.location = (hsv.location.x - 400, hsv.location.y)
            rng = tree.nodes.new("ShaderNodeMapRange")
            rng.name = "SET_GRASS_RANGE"
            rng.location = (hsv.location.x - 200, hsv.location.y)
            tree.links.new(src, hsv.inputs["Color"])
            tree.links.new(hsv.outputs["Color"], bsdf.inputs["Base Color"])
            tree.links.new(noise.outputs["Fac"], rng.inputs["Value"])
            tree.links.new(rng.outputs["Result"], hsv.inputs["Value"])
        tree.nodes["SET_GRASS_NOISE"].inputs["Scale"].default_value = 12.0
        tree.nodes["SET_GRASS_NOISE"].inputs["Detail"].default_value = 3.0
        rng = tree.nodes["SET_GRASS_RANGE"]
        rng.inputs["From Min"].default_value = 0.3
        rng.inputs["From Max"].default_value = 0.7
        rng.inputs["To Min"].default_value = 0.45   # jasność diffuse: 0.45-0.78
        rng.inputs["To Max"].default_value = 0.78
        hsv.inputs["Saturation"].default_value = 1.15
        rough = bsdf.inputs["Roughness"]
        for link in list(rough.links):
            tree.links.remove(link)
        rough.default_value = 0.95
        bsdf.inputs["Specular IOR Level"].default_value = 0.05
        print(f"  trawa: {mat.name} — diffuse ~x0.6 z łatami, rough 0.95, spec 0.05")


def _grass_clump():
    """Mesh kępki trawy: ~9 pochylonych trójkątnych źdźbeł, wysokość 5-12 cm."""
    verts, faces = [], []
    for _ in range(9):
        ang = random.uniform(0, math.tau)
        r = random.uniform(0, 0.045)
        bx, by = r * math.cos(ang), r * math.sin(ang)
        a2 = random.uniform(0, math.tau)
        w = random.uniform(0.005, 0.009)
        h = random.uniform(0.05, 0.12)
        lx, ly = random.uniform(-0.04, 0.04), random.uniform(-0.04, 0.04)
        i = len(verts)
        verts += [(bx - w * math.cos(a2), by - w * math.sin(a2), 0.0),
                  (bx + w * math.cos(a2), by + w * math.sin(a2), 0.0),
                  (bx + lx, by + ly, h)]
        faces.append((i, i + 1, i + 2))
    mesh = bpy.data.meshes.new("SET_GRASS_CLUMP")
    mesh.from_pydata(verts, [], faces)
    mat = bpy.data.materials.get("SET_GRASS_BLADE")
    if mat is None:
        mat = bpy.data.materials.new("SET_GRASS_BLADE")
        mat.use_nodes = True
        bsdf = find_node(mat.node_tree, "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = (0.045, 0.11, 0.025, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.9
        bsdf.inputs["Specular IOR Level"].default_value = 0.05
    mesh.materials.append(mat)
    obj = bpy.data.objects.new("SET_GRASS_CLUMP", mesh)
    obj.hide_render = obj.hide_viewport = True  # tylko źródło instancji dla GN
    bpy.context.scene.collection.objects.link(obj)
    return obj


def add_grass_blades():
    """Źdźbła 3D: punkty rozsiane raycastem po powierzchniach z materiałem trawy
    (gęściej blisko kamery), na nich kępki instancjonowane Geometry Nodes.
    Deterministyczne (stały seed). Idempotentne — drugi raz nic nie dodaje."""
    if bpy.data.objects.get("SET_GRASS_POINTS") is not None:
        print("  trawa 3D: już jest (SET_GRASS_POINTS)")
        return
    random.seed(42)
    scene = bpy.context.scene
    ground = bpy.data.objects.get("GROUND.001")
    if ground is None:
        print("  ! brak GROUND.001 — pomijam trawę 3D")
        return
    corners = [ground.matrix_world @ Vector(c) for c in ground.bound_box]
    xs, ys = [c.x for c in corners], [c.y for c in corners]
    z_top = max(c.z for c in corners) + 5.0
    cam = scene.camera.matrix_world.translation
    area = (max(xs) - min(xs)) * (max(ys) - min(ys))
    dg = bpy.context.evaluated_depsgraph_get()
    down = Vector((0.0, 0.0, -1.0))

    points = []
    for _ in range(int(area * 60)):  # 60 kandydatów/m^2, rzadziej daleko od kamery
        x = random.uniform(min(xs), max(xs))
        y = random.uniform(min(ys), max(ys))
        hit, loc, normal, face, obj, _m = scene.ray_cast(dg, Vector((x, y, z_top)), down)
        if not hit:
            continue
        data = obj.original.data
        if face >= len(data.polygons):
            continue
        slot = data.polygons[face].material_index
        mat = obj.original.material_slots[slot].material if slot < len(obj.original.material_slots) else None
        if mat is None or "grass" not in mat.name.lower():
            continue  # ścieżka, taras itd. — nie trawa
        if abs(normal.z) < 0.95:
            p = 1.0  # skarpy: pełna gęstość, żeby źdźbła czytelnie wychodziły na wierzch
        else:
            d = math.hypot(x - cam.x, y - cam.y)
            p = 1.0 if d <= 14 else 0.12 if d >= 24 else 1.0 - 0.088 * (d - 14)
        if random.random() <= p:
            points.append(loc)

    mesh = bpy.data.meshes.new("SET_GRASS_POINTS")
    mesh.from_pydata([tuple(p) for p in points], [], [])
    holder = bpy.data.objects.new("SET_GRASS_POINTS", mesh)
    scene.collection.objects.link(holder)

    ng = bpy.data.node_groups.new("SET_GRASS_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n_in = ng.nodes.new("NodeGroupInput")
    n_out = ng.nodes.new("NodeGroupOutput")
    info = ng.nodes.new("GeometryNodeObjectInfo")
    info.inputs["Object"].default_value = _grass_clump()
    info.inputs["As Instance"].default_value = True
    rot = ng.nodes.new("FunctionNodeRandomValue")   # obrót Z: wejścia/wyjścia FLOAT to indeksy 2/3 i 1
    rot.data_type = "FLOAT"
    rot.inputs[2].default_value = 0.0
    rot.inputs[3].default_value = math.tau
    comb = ng.nodes.new("ShaderNodeCombineXYZ")
    scale = ng.nodes.new("FunctionNodeRandomValue")
    scale.data_type = "FLOAT"
    scale.inputs[2].default_value = 0.7
    scale.inputs[3].default_value = 1.4
    scale.inputs[8].default_value = 7   # inny seed niż obrót
    iop = ng.nodes.new("GeometryNodeInstanceOnPoints")
    ng.links.new(n_in.outputs["Geometry"], iop.inputs["Points"])
    ng.links.new(info.outputs["Geometry"], iop.inputs["Instance"])
    ng.links.new(rot.outputs[1], comb.inputs["Z"])
    ng.links.new(comb.outputs["Vector"], iop.inputs["Rotation"])
    ng.links.new(scale.outputs[1], iop.inputs["Scale"])
    ng.links.new(iop.outputs["Instances"], n_out.inputs["Geometry"])
    holder.modifiers.new("SET_GRASS_GN", "NODES").node_group = ng
    print(f"  trawa 3D: {len(points)} kępek (~{9 * len(points)} źdźbeł), gęściej przy kamerze")


def apply_grass():
    """Flaga --grass: korekta materiału trawnika + źdźbła 3D przy kamerze."""
    fix_grass_materials()
    add_grass_blades()


def setup_gpu():
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for dev_type in ("OPTIX", "CUDA", "HIP", "ONEAPI"):
        try:
            prefs.compute_device_type = dev_type
            if prefs.get_devices_for_type(dev_type):
                for d in prefs.devices:
                    d.use = True
                bpy.context.scene.cycles.device = "GPU"
                print(f"render: GPU ({dev_type})")
                return
        except Exception:
            continue
    print("render: CPU (nie znalazłem GPU)")


def render_png(out_path, quick=False):
    s = bpy.context.scene
    if quick:
        s.render.resolution_percentage = 33
        s.cycles.samples = 16
    else:
        s.render.resolution_percentage = 100
    s.render.filepath = str(out_path)
    bpy.ops.render.render(write_still=True)
    print(f"Render: {out_path}")


def apply_set(chosen):
    """Nakłada kolory zestawu na materiały (idempotentnie)."""
    print(f"Zestaw: {chosen['name']} ({chosen['tag']})")
    for role in MATERIAL_MAP:
        entry = chosen.get(role)
        if not entry:
            continue
        print(f"{role}: {entry['name']} {entry.get('code', '')} {entry['c']}")
        mats = materials_for_role(role)
        if not mats:
            print(f"  ! brak materiałów dla roli {role!r}")
        for mat in mats:
            apply_color(mat, entry["c"])


def slugify(name):
    """ASCII-slug: 'Czerń nordycka' -> 'czern-nordycka'."""
    name = name.lower().replace("ł", "l")
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", name).strip("-")


def set_slug(chosen):
    return slugify(chosen["name"])


def resolve_set(sets, set_id):
    """Zestaw po indeksie lub nazwie (dla --set / --base)."""
    if set_id.isdigit():
        return sets[int(set_id)]
    chosen = next((s for s in sets if s["name"].lower() == set_id.lower()), None)
    if chosen is None:
        sys.exit(f"Nie ma zestawu {set_id!r} — użyj --list")
    return chosen


def progress_line(done, total, durations):
    """Pasek postępu z ETA na bazie średniej z dotychczasowych renderów.
    Blender i tak przewija konsolę logami, więc zwykła linia zamiast \\r."""
    width = 30
    filled = round(width * done / total)
    bar = "#" * filled + "-" * (width - filled)
    line = f"[{bar}] {done}/{total} ({100 * done // total}%)"
    if durations:
        avg = sum(durations) / len(durations)
        line += f"  śr. {avg:.0f}s/render"
        if done < total:
            eta = avg * (total - done)
            end = time.strftime("%H:%M", time.localtime(time.time() + eta))
            line += (f"  ETA {time.strftime('%H:%M:%S', time.gmtime(eta))}"
                     f" (koniec ~{end})")
    return line


def render_all(sets, args):
    """Wszystkie kombinacje zestaw x okna x dachówka w jednej sesji,
    bez zapisywania .blend. Istniejące PNG pomija (można wznawiać)."""
    all_sets = sets
    if args.only:
        wanted = [w.strip() for w in args.only.split(",") if w.strip()]
        sets = []
        for w in wanted:
            if w.isdigit():
                sets.append(all_sets[int(w)])
            else:
                s = next((s for s in all_sets if s["name"].lower() == w.lower()), None)
                if s is None:
                    sys.exit(f"Nie ma zestawu {w!r} — użyj --list")
                sets.append(s)
    windows = [args.window] if args.window else sorted(VARIANTS["window"])
    if args.keep_tiles:
        tiles = [None]  # dachówka bez zmian — zostaje ta z pliku
    elif args.tiles:
        tiles = [args.tiles]
    else:
        tiles = sorted(VARIANTS["tiles"])

    out_dir = Path(args.out_dir) if args.out_dir else \
        Path(bpy.data.filepath).parent / "renders"
    out_dir.mkdir(parents=True, exist_ok=True)

    sun_slug = parse_when(args.sun_real).strftime("sun%Y%m%d-%H%M") if args.sun_real else None
    combos = []
    for chosen in sets:
        # indeks zestawu w nazwie pliku ułatwia sortowanie i mapowanie na data.js
        idx = all_sets.index(chosen)
        for window in windows:
            for tile in tiles:
                parts = [OUT_PREFIX, f"{idx:02d}", set_slug(chosen), window]
                if tile:
                    parts.append(tile)
                if sun_slug:
                    parts.append(sun_slug)
                if args.sky:
                    parts.append("sky")
                if args.grass:
                    parts.append("grass")
                out = (out_dir / "_".join(parts)).with_suffix(".png")
                combos.append((chosen, window, tile, out))
    pending = [c for c in combos if not c[3].exists()]
    skipped = len(combos) - len(pending)
    tiles_desc = "dach bez zmian" if args.keep_tiles else f"{len(tiles)} dachówki"
    print(f"Kombinacji: {len(combos)} ({len(sets)} zestawów "
          f"x {len(windows)} okna x {tiles_desc}) -> {out_dir}")
    if skipped:
        print(f"Pomijam {skipped} już wyrenderowanych.")
    if not pending:
        print("Nic do zrobienia.")
        return

    if args.realism:
        apply_realism(sky=args.sky)
    elif args.sun_real:
        apply_sun_real(args.sun_real, sky=args.sky)
    if args.grass:
        apply_grass()
    setup_gpu()
    durations = []
    for i, (chosen, window, tile, out) in enumerate(pending, 1):
        print(f"\n{progress_line(i - 1, len(pending), durations)}")
        print(f"[{i}/{len(pending)}] {chosen['name']} / {window} / {tile or 'dach bez zmian'}")
        t0 = time.monotonic()
        apply_set(chosen)
        choose_variant("window", window)
        if tile:
            choose_variant("tiles", tile)
        render_png(out, quick=args.quick)
        durations.append(time.monotonic() - t0)
    print(f"\n{progress_line(len(pending), len(pending), durations)}")
    total = time.strftime("%H:%M:%S", time.gmtime(sum(durations)))
    print(f"Gotowe: {len(pending)} wyrenderowanych w {total}, "
          f"{skipped} pominiętych (już istniały).")


def render_palette(sets, args):
    """Wszystkie kolory palety Jotun Demidekk (const DATA) na elewacji, przy
    stałym zestawie bazowym dla dachu/okien/detali/drzwi (--base, domyślnie 0).
    Resume jak w --all: istniejące PNG są pomijane."""
    palette = [c for c in load_palette() if c.get("hex")]
    skipped_null = 72 - len(palette) if len(palette) < 72 else 0
    if args.only:
        wanted = {w.strip().lower() for w in args.only.split(",") if w.strip()}
        palette = [c for c in palette
                   if c["code"].lower() in wanted or c["name"].lower() in wanted]
        if not palette:
            sys.exit("--only nie pasuje do żadnego koloru palety (podaj kod lub nazwę)")
    base = resolve_set(sets, args.base or "0")
    windows = [args.window] if args.window else sorted(VARIANTS["window"])
    if args.keep_tiles:
        tiles = [None]
    elif args.tiles:
        tiles = [args.tiles]
    else:
        tiles = sorted(VARIANTS["tiles"])

    out_dir = Path(args.out_dir) if args.out_dir else \
        Path(bpy.data.filepath).parent / "renders"
    out_dir.mkdir(parents=True, exist_ok=True)

    sun_slug = parse_when(args.sun_real).strftime("sun%Y%m%d-%H%M") if args.sun_real else None
    combos = []
    for color in palette:
        for window in windows:
            for tile in tiles:
                parts = [OUT_PREFIX, "pal", color["code"], slugify(color["name"]), window]
                if tile:
                    parts.append(tile)
                if sun_slug:
                    parts.append(sun_slug)
                if args.sky:
                    parts.append("sky")
                if args.grass:
                    parts.append("grass")
                out = (out_dir / "_".join(parts)).with_suffix(".png")
                combos.append((color, window, tile, out))
    pending = [c for c in combos if not c[3].exists()]
    skipped = len(combos) - len(pending)
    tiles_desc = "dach bez zmian" if args.keep_tiles else f"{len(tiles)} dachówki"
    print(f"Paleta: {len(combos)} kombinacji ({len(palette)} kolorów "
          f"x {len(windows)} okna x {tiles_desc}), baza: {base['name']} -> {out_dir}")
    if skipped_null:
        print(f"Pomijam {skipped_null} kolorów bez hex w danych.")
    if skipped:
        print(f"Pomijam {skipped} już wyrenderowanych.")
    if not pending:
        print("Nic do zrobienia.")
        return

    if args.realism:
        apply_realism(sky=args.sky)
    elif args.sun_real:
        apply_sun_real(args.sun_real, sky=args.sky)
    if args.grass:
        apply_grass()
    setup_gpu()
    apply_set(base)
    fac_mats = materials_for_role("fac")
    durations = []
    for i, (color, window, tile, out) in enumerate(pending, 1):
        print(f"\n{progress_line(i - 1, len(pending), durations)}")
        print(f"[{i}/{len(pending)}] {color['code']} {color['name']} ({color['hex']}) "
              f"/ {window} / {tile or 'dach bez zmian'}")
        t0 = time.monotonic()
        for mat in fac_mats:
            apply_color(mat, color["hex"])
        choose_variant("window", window)
        if tile:
            choose_variant("tiles", tile)
        render_png(out, quick=args.quick)
        durations.append(time.monotonic() - t0)
    print(f"\n{progress_line(len(pending), len(pending), durations)}")
    total = time.strftime("%H:%M:%S", time.gmtime(sum(durations)))
    print(f"Gotowe: {len(pending)} wyrenderowanych w {total}, "
          f"{skipped} pominiętych (już istniały).")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", dest="set_id", help="nazwa lub indeks zestawu")
    parser.add_argument("--list", action="store_true", help="wypisz zestawy")
    parser.add_argument("--inplace", action="store_true", help="nadpisz oryginalny plik")
    parser.add_argument("--window", choices=sorted(VARIANTS["window"]), help="wariant okien")
    parser.add_argument("--tiles", choices=sorted(VARIANTS["tiles"]), help="wariant dachówki")
    parser.add_argument("--render", action="store_true", help="wyrenderuj PNG obok pliku")
    parser.add_argument("--all", action="store_true",
                        help="wyrenderuj wszystkie kombinacje zestaw x okna x dachówka "
                             "(bez zapisywania .blend); --window/--tiles zawężają warianty")
    parser.add_argument("--keep-tiles", action="store_true",
                        help="dla --all: nie przełączaj dachówki (zostaje ta z pliku) — "
                             "o połowę mniej kombinacji")
    parser.add_argument("--palette", action="store_true",
                        help="wyrenderuj wszystkie kolory palety Jotun Demidekk (const DATA "
                             "w data.js) na elewacji, przy stałym zestawie bazowym (--base); "
                             "--only zawęża po kodach/nazwach kolorów")
    parser.add_argument("--base", help="dla --palette: zestaw bazowy na dach/okna/detale/drzwi "
                                       "(indeks lub nazwa), domyślnie 0")
    parser.add_argument("--only", help="dla --all: lista zestawów (indeksy lub nazwy) po przecinku; "
                                       "dla --palette: lista kodów/nazw kolorów")
    parser.add_argument("--out-dir", help="dla --all: katalog na PNG (domyślnie renders/ obok .blend)")
    parser.add_argument("--quick", action="store_true",
                        help="dla --all: szybki podgląd (33%% rozdzielczości, 16 sampli)")
    look = parser.add_mutually_exclusive_group()
    look.add_argument("--realism", action="store_true",
                      help="AgX + exposure +0.5 + lampa Sun (azymut +120° od kamery, "
                           "elewacja 50°, energia 5) — nie mieszać z renderami bez tej "
                           "flagi w jednym katalogu (wznawianie pominęłoby stare PNG)")
    look.add_argument("--sun-real", metavar="'RRRR-MM-DD GG:MM'",
                      help="jak --realism, ale słońce w prawdziwej pozycji astronomicznej "
                           "nad działką dla podanego lokalnego czasu — do analizy cieni; "
                           "nazwy plików dostają sufiks z datą i godziną")
    parser.add_argument("--sky", action="store_true",
                        help="fizyczne niebo (Sky Texture/Nishita) sprzężone ze słońcem "
                             "zamiast pochmurnego HDRI — wymaga --realism albo --sun-real")
    parser.add_argument("--grass", action="store_true",
                        help="realistyczny trawnik: ciemniejszy, nasycony diffuse z łatami, "
                             "matowy materiał + źdźbła 3D (Geometry Nodes) zagęszczane "
                             "przy kamerze; działa z każdym trybem")
    args = parser.parse_args(argv)
    if args.sky and not (args.realism or args.sun_real):
        parser.error("--sky wymaga --realism albo --sun-real (niebo musi znać pozycję słońca)")

    sets = load_sets()
    if args.palette or args.all or args.set_id:
        fix_data_colorspaces()
    if args.palette:  # ma pierwszeństwo przed --all (render_all.sh zawsze dokłada --all)
        if args.set_id:
            parser.error("--palette nie łączy się z --set")
        render_palette(sets, args)
        return
    if args.all:
        render_all(sets, args)
        return
    if args.list or not args.set_id:
        for i, s in enumerate(sets):
            print(f"{i:2d}. {s['name']}  ({s['tag']})")
        return

    chosen = resolve_set(sets, args.set_id)

    if args.window:
        choose_variant("window", args.window)
    if args.tiles:
        choose_variant("tiles", args.tiles)
    if args.realism:
        apply_realism(sky=args.sky)
    elif args.sun_real:
        apply_sun_real(args.sun_real, sky=args.sky)
    if args.grass:
        apply_grass()
    apply_set(chosen)

    if args.inplace:
        if Path(bpy.data.filepath).name in PROTECTED:
            sys.exit(f"{Path(bpy.data.filepath).name} to plik bazowy — nie nadpisuję. "
                     "Uruchom bez --inplace, zapiszę kopię.")
        bpy.ops.wm.save_mainfile()
        print(f"Zapisano: {bpy.data.filepath}")
        out = Path(bpy.data.filepath)
    else:
        src = Path(bpy.data.filepath)
        parts = [OUT_PREFIX, set_slug(chosen)] + [v for v in (args.window, args.tiles) if v]
        if args.realism:
            parts.append("realism")
        elif args.sun_real:
            parts.append(parse_when(args.sun_real).strftime("sun%Y%m%d-%H%M"))
        if args.sky:
            parts.append("sky")
        if args.grass:
            parts.append("grass")
        out = src.with_name("_".join(parts) + ".blend")
        bpy.ops.wm.save_as_mainfile(filepath=str(out))
        print(f"Zapisano: {out}")

    if args.render:
        setup_gpu()
        render_png(out.with_suffix(".png"))


main()
