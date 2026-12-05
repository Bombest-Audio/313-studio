#!/usr/bin/env python3
"""Put the Bombest logo and "Bombest" on the back of a shell as a flush two-color inlay.

The stock shell already has an older bomb logo debossed 0.6 mm into the floor. This script:
  1. fills that old deboss (a slab over the logo area, z 0 .. 0.9, inside the 1.5 mm floor);
  2. cuts a 0.6 mm pocket in the shape of the new art (logo from bombest_logo.py + text);
  3. makes the inlay: the same art, 0.6 mm thick, as a second part that fills the pocket.
The back stays flat and the art prints in its own filament on the first 3 layers.

With --no-batteries it also closes both battery hatches: the 8 lid screw bosses come out and the
hatch openings and lid recesses are filled to the full 1.5 mm floor, so the back is solid there.
With --no-sensor-posts it removes the 4 gesture-sensor snap posts.

Print settings: the replica project's A1 + AMS lite setup, the stock shell's infill and top/bottom layers,
arachne with 3 walls (solid 1.5 mm walls), 30 mm/s first layer, flush x1.3, and Bambu PETG Basic in slots 2 (black shell) and 3 (gray art).

The back is seen from below, so the art is mirrored left-right in model space to read correctly
when the box is turned over side to side. Text "up" is +y, toward the connector wall.

Usage (from hardware/enclosure):
  python3 tools/add_back_logo.py p5-shell/313box_p5_shell_deep35.stl --no-batteries --no-sensor-posts --slice
Writes <stem>_logo.stl, <stem>_logo_inlay.stl, <stem>_logo_A1_project.3mf next to the input,
and logo/case_back_art.svg (the art as you see it on the back).
"""
import argparse
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import trimesh
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bombest_logo import logo, write_svg  # noqa: E402

HERE = Path(__file__).resolve().parent
ENCLOSURE = HERE.parent
TEMPLATE = ENCLOSURE / "replica" / "313box_replica_4c_project.3mf"  # A1 + AMS lite, 4 filaments
STOCK = ENCLOSURE / "p5-shell" / "313box_p5_shell_A1_project.3mf"
BAMBU = Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
FONT = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"

TEXT = "Bombest"
LOGO_R = 15.0  # outer ring radius, mm
LOGO_C = (130.0, 156.0)  # ring centre, as seen from the back (before mirroring)
TEXT_CAP = 3.5  # cap height, mm
TEXT_BASELINE = 135.0  # keeps a 2.5 mm gap under the rings
MIRROR_X = 130.0  # mirror line; the floor art area is centred here
INLAY_DEPTH = 0.6  # 3 layers at 0.2 mm
FILL = box(100.0, 128.0, 160.0, 180.0)  # covers the old deboss, clear of grille and hatches
FILL_Z = 0.9
FLOOR_TOP = 1.5
# Battery hatches (measured from 313box_p5_shell.stl): lid recess boxes, and the lid screw bosses
# (6 x 6 mm, floor to z 11.4). Padded 0.3 mm when used. Nothing else sits inside them.
HATCHES = [(63.3, 77.5, 91.7, 134.5), (164.3, 77.5, 192.7, 134.5)]
HATCH_BOSSES = [
    (63.0, 118.0, 69.0, 124.0), (86.0, 118.0, 92.0, 124.0), (63.0, 88.0, 69.0, 94.0), (86.0, 88.0, 92.0, 94.0),
    (164.0, 118.0, 170.0, 124.0), (187.0, 118.0, 193.0, 124.0), (164.0, 88.0, 170.0, 94.0), (187.0, 88.0, 193.0, 94.0),
]
HATCH_BOSS_TOP = 11.4
# Gesture-sensor snap posts (1.6 x 5 mm, with hook lips toward the middle). After deepening they
# stand about 33 mm tall and print badly, so --no-sensor-posts removes them. Nothing else is inside.
SENSOR_POSTS = [(164.0, 159.0, 167.4, 164.4), (164.0, 169.8, 167.4, 175.2), (188.6, 159.0, 192.0, 164.4), (188.6, 169.8, 192.0, 175.2)]
BED_CENTER = 128.0
SHELL_FILAMENT, ART_FILAMENT = 2, 3  # AMS lite slots: 2 = black shell, 3 = gray art
SLOT_COLOURS = {SHELL_FILAMENT: "#000000", ART_FILAMENT: "#8E9089"}
# Purge volumes (mm3) between the two used slots, before flush_multiplier. The template matrix is
# for its own colors; these follow Bambu's values for similar pairs (dark to light needs more).
FLUSH = {(SHELL_FILAMENT, ART_FILAMENT): 450, (ART_FILAMENT, SHELL_FILAMENT): 200}
# Process settings carried over from the stock shell project (the template is the replica's).
SHELL_PROCESS = ("sparse_infill_density", "sparse_infill_pattern", "top_shell_layers", "bottom_shell_layers")
# Set outright. arachne + 3 walls makes the 1.5 mm walls solid (classic with 2 left a hollow core);
# a slower first layer and more flush help PETG on the two-color layers.
PROCESS = {"wall_generator": "arachne", "wall_loops": "3", "initial_layer_speed": ["30"], "flush_multiplier": ["1.3"]}
# Bambu system filament preset for both used slots, resolved through its inherits chain.
FILAMENT_PRESET = "Bambu PETG Basic @BBL A1"
PROFILES = Path("/Applications/BambuStudio.app/Contents/Resources/profiles/BBL/filament")
PRESET_META = {"type", "name", "from", "inherits", "instantiation", "setting_id", "filament_id", "compatible_printers", "description"}


def filament_preset(name):
    """The fully resolved Bambu system filament preset `name` (child values win over parents)."""
    index = {}
    for f in PROFILES.rglob("*.json"):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and "name" in d:
            index.setdefault(d["name"], d)
    chain, n = [], name
    while n:
        if n not in index:
            sys.exit(f"Bambu profile '{n}' not found under {PROFILES}")
        chain.append(index[n])
        n = index[n].get("inherits")
    resolved = {}
    for d in reversed(chain):
        resolved.update(d)
    return resolved


def apply_filament(settings, slot, preset):
    """Write a resolved preset into 1-based filament `slot` of the project's per-filament lists."""
    i = slot - 1
    count = len(settings["filament_settings_id"])
    for k, v in preset.items():
        if k in PRESET_META or not isinstance(settings.get(k), list) or len(settings[k]) != count:
            continue
        settings[k][i] = v[0] if isinstance(v, list) else v
    settings["filament_settings_id"][i] = preset["name"]
    settings["filament_ids"][i] = preset["filament_id"]


def text_shape(s, cap, baseline, cx):
    fp = FontProperties(fname=FONT)
    cap_em = TextPath((0, 0), "H", size=1, prop=fp).get_extents().height
    tp = TextPath((0, 0), s, size=cap / cap_em, prop=fp)
    shape = Polygon()
    for ring in tp.to_polygons():
        if len(ring) >= 3:
            shape = shape.symmetric_difference(Polygon(ring).buffer(0))
    x0, _, x1, _ = shape.bounds
    return affinity.translate(shape, cx - (x0 + x1) / 2, baseline)


def back_art():
    """The art as seen from the back (reads correctly), in shell XY coordinates."""
    mark = affinity.translate(logo(LOGO_R), *LOGO_C)
    words = text_shape(TEXT, TEXT_CAP, TEXT_BASELINE, LOGO_C[0])
    return unary_union([mark, words])


def extrude(shape, z0, z1):
    parts = [trimesh.creation.extrude_polygon(p, z1 - z0) for p in getattr(shape, "geoms", [shape])]
    m = trimesh.util.concatenate(parts)
    m.apply_translation([0, 0, z0])
    return m


def section(mesh, z):
    s = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    return unary_union(list(s.to_planar(to_2D=np.eye(4))[0].polygons_full))


def close_hatches(shell):
    """Remove the lid screw bosses and fill both hatch openings to a solid 1.5 mm floor."""
    # Outer bosses sit against the side walls (inner faces at x 62.7 and 193.3); stop the cut
    # 0.1 mm short of them so it never nicks a wall.
    bosses = [
        trimesh.creation.box(bounds=[[max(x0 - 0.3, 62.8), y0 - 0.3, FLOOR_TOP], [min(x1 + 0.3, 193.2), y1 + 0.3, HATCH_BOSS_TOP + 0.5]])
        for x0, y0, x1, y1 in HATCH_BOSSES
    ]
    shell = trimesh.boolean.difference([shell, *bosses], engine="manifold")
    # Keep the fill inside the shell's outer outline (the hatch boxes reach into the rounded lobes).
    outline = Polygon(max(getattr(section(shell, 0.3), "geoms", [section(shell, 0.3)]), key=lambda p: p.area).exterior)
    plugs = [extrude(box(*b).buffer(0.3, join_style=2).intersection(outline.buffer(-0.2)), 0.0, FLOOR_TOP) for b in HATCHES]
    shell = trimesh.boolean.union([shell, *plugs], engine="manifold")
    for z in (0.3, 1.2):
        holes = [h for p in getattr(section(shell, z), "geoms", [section(shell, z)]) for h in p.interiors
                 if any(Polygon(h).intersects(box(*b)) for b in HATCHES)]
        if holes:
            sys.exit(f"hatch area still has {len(holes)} hole(s) at z={z}")
    return shell


def remove_sensor_posts(shell):
    posts = [trimesh.creation.box(bounds=[[x0, y0, FLOOR_TOP], [x1, y1, shell.bounds[1][2] + 1]]) for x0, y0, x1, y1 in SENSOR_POSTS]
    shell = trimesh.boolean.difference([shell, *posts], engine="manifold")
    left = [p for p in getattr(section(shell, 20.0), "geoms", []) if any(p.intersects(box(*b)) for b in SENSOR_POSTS)]
    if left:
        sys.exit("sensor posts still present at z=20")
    return shell


def plain_back(shell_path, no_batteries=False, no_sensor_posts=False):
    """Prepare the deep shell and fill the original deboss in the back."""
    shell = trimesh.load(shell_path, force="mesh")
    if no_batteries:
        shell = close_hatches(shell)
    if no_sensor_posts:
        shell = remove_sensor_posts(shell)
    if not FILL.within(section(shell, 1.2)):
        sys.exit("fill slab is not inside solid floor; check FILL against this shell")
    slab = trimesh.creation.box(bounds=[[*FILL.bounds[:2], 0], [*FILL.bounds[2:], FILL_Z]])
    return trimesh.boolean.union([shell, slab], engine="manifold")


def build(shell_path, no_batteries=False, no_sensor_posts=False):
    filled = plain_back(shell_path, no_batteries, no_sensor_posts)
    art = affinity.scale(back_art(), xfact=-1, yfact=1, origin=(MIRROR_X, 0))
    if not art.within(FILL.buffer(-1.0)):
        sys.exit("art does not fit inside the fill slab with 1 mm to spare")
    pocket = extrude(art, -1.0, INLAY_DEPTH)
    body = trimesh.boolean.difference([filled, pocket], engine="manifold")
    inlay = extrude(art, 0.0, INLAY_DEPTH)
    for name, m in (("shell", body), ("inlay", inlay)):
        if not m.is_watertight:
            sys.exit(f"{name} mesh is not watertight")
    return body, inlay


def object_xml(meshes, half_z, header):
    lines = [header]
    for oid, mesh in meshes:
        v = mesh.vertices - [BED_CENTER, BED_CENTER, half_z]
        lines.append(f'  <object id="{oid}" type="model">\n   <mesh>\n    <vertices>')
        lines += [f'     <vertex x="{x:.7g}" y="{y:.7g}" z="{z:.7g}"/>' for x, y, z in v]
        lines.append("    </vertices>\n    <triangles>")
        lines += [f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in mesh.faces]
        lines.append("    </triangles>\n   </mesh>\n  </object>")
    lines += [" </resources>", " <build/>", "</model>", ""]
    return "\n".join(lines)


def project(body, inlay, out, names):
    half_z = body.bounds[1][2] / 2
    with zipfile.ZipFile(TEMPLATE) as tpl, zipfile.ZipFile(STOCK) as stock:
        settings = json.loads(tpl.read("Metadata/project_settings.config"))
        stock_settings = json.loads(stock.read("Metadata/project_settings.config"))
        for k in SHELL_PROCESS:
            settings[k] = stock_settings[k]
        settings.update(PROCESS)
        preset = filament_preset(FILAMENT_PRESET)
        for slot in (SHELL_FILAMENT, ART_FILAMENT):
            apply_filament(settings, slot, preset)
            settings["filament_colour"][slot - 1] = SLOT_COLOURS[slot]
        n = len(settings["filament_colour"])
        for (a, b), v in FLUSH.items():
            settings["flush_volumes_matrix"][(a - 1) * n + (b - 1)] = str(v)
        old = tpl.read("3D/Objects/object_1.model").decode()
        header = old[: old.index("  <object")].rstrip("\n")
        main = tpl.read("3D/3dmodel.model").decode()
        comps = (
            '   <components>\n'
            '    <component p:path="/3D/Objects/object_1.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
            '    <component p:path="/3D/Objects/object_1.model" objectid="2" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
            '   </components>'
        )
        main = re.sub(r"   <components>.*?</components>", comps, main, flags=re.S)
        main = main.replace('object id="5"', 'object id="3"').replace('objectid="5"', 'objectid="3"')
        main = re.sub(r'(<item objectid="3"[^>]*transform="1 0 0 0 1 0 0 0 1 )[^"]*', rf"\g<1>{BED_CENTER:g} {BED_CENTER:g} {half_z:g}", main)

        def part(pid, name, mesh, filament):
            return (
                f'    <part id="{pid}" subtype="normal_part">\n'
                f'      <metadata key="name" value="{name}"/>\n'
                f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                f'      <metadata key="source_file" value="{name}"/>\n'
                f'      <metadata key="extruder" value="{filament}"/>\n'
                f'      <mesh_stat face_count="{len(mesh.faces)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n'
                f'    </part>\n'
            )

        model_settings = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <object id="3">\n'
            '    <metadata key="name" value="shell"/>\n'
            f'    <metadata key="extruder" value="{SHELL_FILAMENT}"/>\n'
            + part(1, names[0], body, SHELL_FILAMENT)
            + part(2, names[1], inlay, ART_FILAMENT)
            + '  </object>\n  <plate>\n    <metadata key="plater_id" value="1"/>\n'
            '    <metadata key="plater_name" value=""/>\n    <metadata key="locked" value="false"/>\n'
            '    <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
            '    <model_instance>\n      <metadata key="object_id" value="3"/>\n'
            '      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="1"/>\n'
            '    </model_instance>\n  </plate>\n</config>\n'
        )
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name in ("[Content_Types].xml", "_rels/.rels", "3D/_rels/3dmodel.model.rels", "Metadata/cut_information.xml", "Metadata/filament_sequence.json"):
                z.writestr(name, tpl.read(name))
            z.writestr("3D/3dmodel.model", main)
            z.writestr("3D/Objects/object_1.model", object_xml([(1, body), (2, inlay)], half_z, header))
            z.writestr("Metadata/project_settings.config", json.dumps(settings, indent=4))
            z.writestr("Metadata/model_settings.config", model_settings)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("shell", type=Path)
    ap.add_argument("--slice", action="store_true")
    ap.add_argument("--no-batteries", action="store_true", help="close both battery hatches and remove their lid bosses")
    ap.add_argument("--no-sensor-posts", action="store_true", help="remove the 4 gesture-sensor snap posts")
    args = ap.parse_args()
    stem = args.shell.with_suffix("")
    body, inlay = build(args.shell, args.no_batteries, args.no_sensor_posts)
    body_p, inlay_p = Path(f"{stem}_logo.stl"), Path(f"{stem}_logo_inlay.stl")
    body.export(body_p)
    inlay.export(inlay_p)
    write_svg(back_art(), ENCLOSURE / "logo" / "case_back_art.svg")
    out = Path(f"{stem}_logo_A1_project.3mf")
    project(body, inlay, out, (body_p.name, inlay_p.name))
    print(f"wrote {body_p.name}, {inlay_p.name}, {out.name}, logo/case_back_art.svg")
    if args.slice:
        sliced = out.with_name(out.stem + ".sliced.3mf")
        r = subprocess.run([str(BAMBU), "--slice", "0", "--export-3mf", str(sliced.resolve()), str(out.resolve())], capture_output=True, text=True)
        if r.returncode != 0 or not sliced.exists():
            print(r.stdout[-3000:], r.stderr[-3000:], sep="\n")
            sys.exit(f"Bambu Studio CLI failed (exit {r.returncode}); {out.name} is unsliced")
        sliced.replace(out)
        print(f"sliced {out.name}")


if __name__ == "__main__":
    main()
