#!/usr/bin/env python3
"""Build the two-colour A1 + AMS lite projects for the top shell and the small parts (black and gray PETG).

Reads the per-colour STLs that make_top_shell.py writes to top-shell/color/ and puts each one in its
AMS lite slot. Both projects use the same two spools, so nothing is reloaded between them:

  slot 2  Bambu PETG Basic Black    shell, pads and side keys; knob pointers
  slot 3  Bambu PETG Basic Gray     key rings, knob numbers, shoulder bars, 313 mark; knobs, gauge, rest

The same two slots as the PETG bottom shell with the back logo, so the AMS lite doesn't need reloading.
Slots 1 and 4 are set to the same PETG presets but not used.

Settings come from the 4-colour replica project (A1 + AMS lite, Textured PEI, prime tower), with the
stock shell's infill and shells, brim off (it would weld the print-in-place caps to the lid) and
Bambu's PETG Basic preset in every slot, a 30 mm/s first layer and flush x1.3 (PETG needs more purge),
as in the PETG back-logo project.

Usage (from hardware/enclosure):
  python3 tools/make_top_shell.py
  python3 tools/make_color_projects.py --slice
"""
import argparse
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import trimesh

HERE = Path(__file__).resolve().parent
ENCLOSURE = HERE.parent
COLOR = ENCLOSURE / "top-shell" / "color"
TEMPLATE = ENCLOSURE / "replica" / "313box_replica_4c_project.3mf"  # A1 + AMS lite, 4 filaments
STOCK = ENCLOSURE / "p5-shell" / "313box_p5_shell_A1_project.3mf"
BAMBU = Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
PROFILES = Path("/Applications/BambuStudio.app/Contents/Resources/profiles/BBL/filament")
BED_CENTER = 128.0

SLOTS = {  # slot: (Bambu Studio preset, colour)
    1: ("Bambu PETG Basic @BBL A1", "#1B1B1B"),  # not used
    2: ("Bambu PETG Basic @BBL A1", "#1B1B1B"),  # Black
    3: ("Bambu PETG Basic @BBL A1", "#8E9089"),  # Gray
    4: ("Bambu PETG Basic @BBL A1", "#8E9089"),  # not used
}
# Purge volumes (mm3), from slot -> to slot. Dark to light needs the most.
FLUSH = {(2, 3): 450, (3, 2): 200}  # black -> gray needs more, as in the back-logo project
PROJECTS = {
    "313box_p5_top_shell_color_A1_project.3mf": [
        ("313box_p5_top_shell_shell.stl", 2), ("313box_p5_top_shell_pads.stl", 2),
        ("313box_p5_top_shell_keys.stl", 2), ("313box_p5_top_shell_highlight.stl", 3),
        ("313box_p5_top_shell_screen_rest.stl", 2),
    ],
    # batch plates for the event run: two tops per plate, twelve knobs (four boxes) per plate
    "313box_p5_top_shell_x2_color_A1_project.3mf": [
        ("313box_p5_top_shell_x2_shell.stl", 2), ("313box_p5_top_shell_x2_pads.stl", 2),
        ("313box_p5_top_shell_x2_keys.stl", 2), ("313box_p5_top_shell_x2_highlight.stl", 3),
        ("313box_p5_top_shell_x2_screen_rest.stl", 2),
    ],
    # the same plate with the colours swapped (gray top, black outlines and lettering), for when black runs low;
    # the spools stay in their slots, only the parts move
    "313box_p5_top_shell_x2_gray_color_A1_project.3mf": [
        ("313box_p5_top_shell_x2_shell.stl", 3), ("313box_p5_top_shell_x2_pads.stl", 3),
        ("313box_p5_top_shell_x2_keys.stl", 3), ("313box_p5_top_shell_x2_highlight.stl", 2),
        ("313box_p5_top_shell_x2_screen_rest.stl", 3),
    ],
    # trial: ONE gray top at 0.28 mm layers. The 0.4 mm print-in-place gaps may fuse at this layer height, so the
    # trial risks one top, not two: check every cap moves before using 0.28 mm on a two-top plate
    "313box_p5_top_shell_gray_028_color_A1_project.3mf": [
        ("313box_p5_top_shell_shell.stl", 3), ("313box_p5_top_shell_pads.stl", 3),
        ("313box_p5_top_shell_keys.stl", 3), ("313box_p5_top_shell_highlight.stl", 2),
        ("313box_p5_top_shell_screen_rest.stl", 3),
    ],
    "313box_p5_knobs12_color_A1_project.3mf": [
        ("313box_p5_knobs12_knobs.stl", 3), ("313box_p5_knobs12_pointers.stl", 2),
    ],
    "313box_p5_knobs3_color_A1_project.3mf": [
        ("313box_p5_knobs3_knobs.stl", 3), ("313box_p5_knobs3_pointers.stl", 2),
    ],
    "313box_p5_small_parts_color_A1_project.3mf": [
        ("313box_p5_small_parts_knobs.stl", 3), ("313box_p5_small_parts_pointers.stl", 2),
        ("313box_p5_small_parts_gauge_rest.stl", 3),
    ],
}
SHELL_PROCESS = ("sparse_infill_density", "sparse_infill_pattern", "top_shell_layers", "bottom_shell_layers")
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
    i = slot - 1
    count = len(settings["filament_settings_id"])
    for k, v in preset.items():
        if k in PRESET_META or not isinstance(settings.get(k), list) or len(settings[k]) != count:
            continue
        settings[k][i] = v[0] if isinstance(v, list) else v
    settings["filament_settings_id"][i] = preset["name"]
    settings["filament_ids"][i] = preset["filament_id"]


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


def project(parts, out, name, extra=None):
    meshes = []
    for stl, slot in parts:
        m = trimesh.load(COLOR / stl, force="mesh")
        if not m.is_watertight:
            sys.exit(f"{stl} is not watertight")
        meshes.append((stl, m, slot))
    half_z = max(m.bounds[1][2] for _, m, _ in meshes) / 2
    with zipfile.ZipFile(TEMPLATE) as tpl, zipfile.ZipFile(STOCK) as stock:
        settings = json.loads(tpl.read("Metadata/project_settings.config"))
        stock_settings = json.loads(stock.read("Metadata/project_settings.config"))
        for k in SHELL_PROCESS:
            settings[k] = stock_settings[k]
        settings["brim_type"] = "no_brim"
        for slot, (preset, colour) in SLOTS.items():
            apply_filament(settings, slot, filament_preset(preset))
            settings["filament_colour"][slot - 1] = colour
        n = len(settings["filament_colour"])
        settings["flush_multiplier"] = ["1.3"]
        settings["initial_layer_speed"] = ["30"]
        settings.update(extra or {})
        for (a, b), v in FLUSH.items():
            settings["flush_volumes_matrix"][(a - 1) * n + (b - 1)] = str(v)

        old = tpl.read("3D/Objects/object_1.model").decode()
        header = old[: old.index("  <object")].rstrip("\n")
        main = tpl.read("3D/3dmodel.model").decode()
        comps = "   <components>\n" + "".join(
            f'    <component p:path="/3D/Objects/object_1.model" objectid="{i}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>\n'
            for i in range(1, len(meshes) + 1)) + "   </components>"
        main = re.sub(r"   <components>.*?</components>", comps, main, flags=re.S)
        main = re.sub(r'(<item objectid="5"[^>]*transform="1 0 0 0 1 0 0 0 1 )[^"]*', rf"\g<1>{BED_CENTER:g} {BED_CENTER:g} {half_z:g}", main)

        def part(pid, stl, mesh, slot):
            return (
                f'    <part id="{pid}" subtype="normal_part">\n'
                f'      <metadata key="name" value="{stl}"/>\n'
                f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                f'      <metadata key="source_file" value="{stl}"/>\n'
                f'      <metadata key="extruder" value="{slot}"/>\n'
                f'      <mesh_stat face_count="{len(mesh.faces)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n'
                f'    </part>\n'
            )

        model_settings = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<config>\n  <object id="5">\n'
            f'    <metadata key="name" value="{name}"/>\n'
            f'    <metadata key="extruder" value="{meshes[0][2]}"/>\n'
            + "".join(part(i, stl, m, slot) for i, (stl, m, slot) in enumerate(meshes, 1))
            + '  </object>\n  <plate>\n    <metadata key="plater_id" value="1"/>\n'
            '    <metadata key="plater_name" value=""/>\n    <metadata key="locked" value="false"/>\n'
            '    <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
            '    <model_instance>\n      <metadata key="object_id" value="5"/>\n'
            '      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="1"/>\n'
            '    </model_instance>\n  </plate>\n</config>\n'
        )
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for f in ("[Content_Types].xml", "_rels/.rels", "3D/_rels/3dmodel.model.rels", "Metadata/cut_information.xml", "Metadata/filament_sequence.json"):
                z.writestr(f, tpl.read(f))
            z.writestr("3D/3dmodel.model", main)
            z.writestr("3D/Objects/object_1.model", object_xml([(i, m) for i, (_, m, _) in enumerate(meshes, 1)], half_z, header))
            z.writestr("Metadata/project_settings.config", json.dumps(settings, indent=4))
            z.writestr("Metadata/model_settings.config", model_settings)
    print(f"wrote {out.name}")


def main():
    global TEMPLATE, STOCK
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--template", type=Path, default=TEMPLATE, help="the 4-colour replica project")
    ap.add_argument("--stock", type=Path, default=STOCK, help="the stock shell project (infill settings)")
    ap.add_argument("--slice", action="store_true")
    ap.add_argument("--only", help="build only the projects whose file name contains this text")
    args = ap.parse_args()
    TEMPLATE, STOCK = args.template, args.stock
    for p in (TEMPLATE, STOCK):
        if not p.exists():
            sys.exit(f"{p} not found; pass --template / --stock")
    for out_name, parts in PROJECTS.items():
        if args.only and args.only not in out_name:
            continue
        out = COLOR.parent / out_name
        extra = {"wipe_tower_x": ["215"], "wipe_tower_y": ["15"]} if "_x2_" in out_name else None  # clear of both tops
        if "_028_" in out_name:
            extra = {**(extra or {}), "layer_height": "0.28"}
        project(parts, out, out_name.replace("_A1_project.3mf", ""), extra)
        if args.slice:
            sliced = out.with_name(out.stem + ".sliced.3mf")
            r = subprocess.run([str(BAMBU), "--slice", "0", "--export-3mf", str(sliced.resolve()), str(out.resolve())],
                               capture_output=True, text=True)
            if r.returncode != 0 or not sliced.exists():
                print(r.stdout[-3000:], r.stderr[-3000:], sep="\n")
                sys.exit(f"Bambu Studio CLI failed on {out.name} (exit {r.returncode}); slice it by hand")
            sliced.replace(out)
            print(f"sliced {out.name}")


if __name__ == "__main__":
    main()
