#!/usr/bin/env python3
"""Build full-plate A1 + AMS lite projects after the single-case fit check.

Three projects, each one plate packed as full as the 256 x 256 mm bed allows:

  batch/313box_batch_top_shells_x3_A1.3mf     3 top shells (new 313 mark) + 3 screen rests
  batch/313box_batch_bottom_shells_x3_A1.3mf  3 bottom shells with the lip and back logo + 3 speaker bars
  batch/313box_batch_knobs_x32_A1.3mf         32 knobs with their pointers (10 cases + 2 spares)

Ten cases: print the top and bottom plates 4 times each (12 of each, 2 spares) and the knob plate once.

Filaments are mapped for a two-spool AMS lite: filament 1 is Bambu PETG Basic Black, filament 2 is Bambu PETG
Basic Gray. Load black in AMS slot 1 and gray in slot 2 and Bambu Studio maps them by colour. Filaments 3 and 4
are left over from the template and unused.

Print settings come from the single-case projects (top-shell/..._color_A1_project.3mf,
bottom-lip/..._lip_A1_project.3mf), which are already tuned for these parts in PETG; only the filament slots,
the layout and the prime tower position change.

Usage (from hardware/enclosure), after make_top_shell.py and make_color_projects.py:
  python3 tools/make_batch_projects.py --slice
"""
import argparse
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import trimesh

from make_a1_project import BAMBU

HERE = Path(__file__).resolve().parent
ENCLOSURE = HERE.parent
COLOR = ENCLOSURE / "top-shell" / "color"
LIP = ENCLOSURE / "bottom-lip"
OUT = ENCLOSURE / "batch"
BED = 256.0
BLACK, GRAY = 1, 2
COLOURS = {1: "#1B1B1B", 2: "#8E9089", 3: "#1B1B1B", 4: "#8E9089"}
FLUSH = {(1, 2): 450, (2, 1): 200}  # mm3; black to gray needs the most

TOP_SET = [(COLOR / "313box_p5_top_shell_shell.stl", BLACK), (COLOR / "313box_p5_top_shell_pads.stl", BLACK),
           (COLOR / "313box_p5_top_shell_keys.stl", BLACK), (COLOR / "313box_p5_top_shell_highlight.stl", GRAY)]
SCREEN_REST = [(COLOR / "313box_p5_top_shell_screen_rest.stl", BLACK)]
BOTTOM_SET = [(LIP / "313box_p5_shell_deep35_logo_lip.stl", BLACK), (LIP / "313box_p5_shell_deep35_logo_lip_inlay.stl", GRAY)]
SPEAKER_BAR = [(LIP / "313box_p5_shell_deep35_logo_lip_speaker_bar.stl", BLACK)]
KNOBS = [(COLOR / "313box_p5_small_parts_knobs.stl", GRAY), (COLOR / "313box_p5_small_parts_pointers.stl", BLACK)]


def load(parts):
    out = []
    for path, fil in parts:
        m = trimesh.load(path, force="mesh")
        if not m.is_watertight:
            sys.exit(f"{path.name} is not watertight")
        out.append((path.stem, m, fil))
    return out


def place(parts, rot, x0, y0):
    """A copy of a part group turned by rot (0 or 90 degrees about z), its footprint's lower-left corner at (x0, y0)."""
    meshes = [(n, m.copy(), f) for n, m, f in parts]
    if rot:
        R = trimesh.transformations.rotation_matrix(np.radians(rot), [0, 0, 1])
        for _, m, _ in meshes:
            m.apply_transform(R)
    lo = np.min([m.bounds[0] for _, m, _ in meshes], axis=0)
    for _, m, _ in meshes:
        m.apply_translation([x0 - lo[0], y0 - lo[1], -lo[2]])
    return meshes


def footprint(parts, rot=0):
    g = place(parts, rot, 0, 0)
    hi = np.max([m.bounds[1] for _, m, _ in g], axis=0)
    return hi[0], hi[1]


def check(objects, tower):
    """Every part on the bed, no two objects' footprints overlapping, nothing on the prime tower."""
    boxes = []
    for parts in objects:
        lo = np.min([m.bounds[0] for _, m, _ in parts], axis=0)
        hi = np.max([m.bounds[1] for _, m, _ in parts], axis=0)
        if lo[0] < 1 or lo[1] < 1 or hi[0] > BED - 1 or hi[1] > BED - 1:
            sys.exit(f"part off the bed: {lo[:2].round(1)} {hi[:2].round(1)}")
        boxes.append((lo[0], lo[1], hi[0], hi[1]))
    boxes.append(tower)
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a[0] < b[2] + 2 and b[0] < a[2] + 2 and a[1] < b[3] + 2 and b[1] < a[3] + 2:
                sys.exit(f"footprints closer than 2 mm: {np.round(a, 1)} {np.round(b, 1)}")


def write(objects, template, out, name, tower_xy):
    with zipfile.ZipFile(template) as tpl:
        settings = json.loads(tpl.read("Metadata/project_settings.config"))
        for slot, colour in COLOURS.items():
            settings["filament_colour"][slot - 1] = colour
        if len(set(settings["filament_settings_id"])) != 1:
            sys.exit(f"{template.name}: expected the same PETG preset in every slot, got {settings['filament_settings_id']}")
        n = len(settings["filament_colour"])
        for (a, b), v in FLUSH.items():
            settings["flush_volumes_matrix"][(a - 1) * n + (b - 1)] = str(v)
        settings["wipe_tower_x"] = [f"{tower_xy[0]:g}"]
        settings["wipe_tower_y"] = [f"{tower_xy[1]:g}"]
        old = tpl.read("3D/Objects/object_1.model").decode()
        mesh_header = old[: old.index("  <object")].rstrip("\n")
        main = tpl.read("3D/3dmodel.model").decode()
        statics = {f: tpl.read(f) for f in ("[Content_Types].xml", "_rels/.rels", "3D/_rels/3dmodel.model.rels",
                                             "Metadata/cut_information.xml", "Metadata/filament_sequence.json")
                   if f in tpl.namelist()}

    mesh_lines, res, items, cfg, plate = [mesh_header], [], [], [], []
    mid, oid = 0, 1000
    for k, parts in enumerate(objects):
        oid += 1
        lo = np.min([m.bounds[0] for _, m, _ in parts], axis=0)
        hi = np.max([m.bounds[1] for _, m, _ in parts], axis=0)
        c = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, hi[2] / 2]
        comps, pcfg = [], []
        for pname, m, fil in parts:
            mid += 1
            v = m.vertices - c
            mesh_lines.append(f'  <object id="{mid}" type="model">\n   <mesh>\n    <vertices>')
            mesh_lines += [f'     <vertex x="{x:.7g}" y="{y:.7g}" z="{z:.7g}"/>' for x, y, z in v]
            mesh_lines.append("    </vertices>\n    <triangles>")
            mesh_lines += [f'     <triangle v1="{a}" v2="{b}" v3="{cc}"/>' for a, b, cc in m.faces]
            mesh_lines.append("    </triangles>\n   </mesh>\n  </object>")
            comps.append(f'    <component p:path="/3D/Objects/object_1.model" objectid="{mid}" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>')
            pcfg.append(f'    <part id="{mid}" subtype="normal_part">\n      <metadata key="name" value="{pname}"/>\n'
                        f'      <metadata key="matrix" value="1 0 0 0 0 1 0 0 0 0 1 0 0 0 0 1"/>\n'
                        f'      <metadata key="extruder" value="{fil}"/>\n'
                        f'      <mesh_stat face_count="{len(m.faces)}" edges_fixed="0" degenerate_facets="0" facets_removed="0" facets_reversed="0" backwards_edges="0"/>\n    </part>\n')
        res.append(f'  <object id="{oid}" type="model">\n   <components>\n' + "\n".join(comps) + "\n   </components>\n  </object>")
        items.append(f'  <item objectid="{oid}" transform="1 0 0 0 1 0 0 0 1 {c[0]:.4f} {c[1]:.4f} {c[2]:.4f}" printable="1"/>')
        cfg.append(f'  <object id="{oid}">\n    <metadata key="name" value="{name}_{k + 1}"/>\n'
                   f'    <metadata key="extruder" value="{parts[0][2]}"/>\n' + "".join(pcfg) + "  </object>\n")
        plate.append(f'    <model_instance>\n      <metadata key="object_id" value="{oid}"/>\n'
                     f'      <metadata key="instance_id" value="0"/>\n      <metadata key="identify_id" value="{oid}"/>\n    </model_instance>\n')
    mesh_lines += [" </resources>", " <build/>", "</model>", ""]
    main = re.sub(r"  <object id=.*</resources>", "\n".join(res) + "\n </resources>", main, flags=re.S)
    main = re.sub(r"<build([^>]*)>.*?</build>", lambda mm: f"<build{mm.group(1)}>\n" + "\n".join(items) + "\n </build>", main, flags=re.S)
    model_settings = ('<?xml version="1.0" encoding="UTF-8"?>\n<config>\n' + "".join(cfg)
                      + '  <plate>\n    <metadata key="plater_id" value="1"/>\n    <metadata key="plater_name" value=""/>\n'
                      '    <metadata key="locked" value="false"/>\n    <metadata key="filament_map_mode" value="Auto For Flush"/>\n'
                      + "".join(plate) + "  </plate>\n</config>\n")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f, data in statics.items():
            z.writestr(f, data)
        z.writestr("3D/3dmodel.model", main)
        z.writestr("3D/Objects/object_1.model", "\n".join(mesh_lines))
        z.writestr("Metadata/project_settings.config", json.dumps(settings, indent=4))
        z.writestr("Metadata/model_settings.config", model_settings)
    print(f"wrote {out.name}: {len(objects)} objects")


def three_up(big, small, gap=3.0, edge=1.5):
    """Two big parts turned 90 degrees along the back, one square-on at the front left; the small parts and the
    prime tower share the front right corner. Returns (objects, tower box, tower xy)."""
    w90, d90 = footprint(big, 90)
    w0, d0 = footprint(big)
    y_back = BED - edge - d90
    if y_back - gap < edge + d0:
        sys.exit("three of these do not fit on one plate")
    objects = [place(big, 90, edge, y_back), place(big, 90, edge + w90 + gap, y_back), place(big, 0, edge, edge)]
    # front-right corner, right of the front part: the small parts stand along the right edge, the prime tower
    # between them and the front part, with the whole depth up to the back row to grow into
    x_free, y_top = edge + w0 + gap, y_back - gap
    sw, _ = footprint(small)
    for i in range(3):
        objects.append(place(small, 0, BED - edge - (i + 1) * sw - i * gap, edge))
    tower = (x_free + 3, edge + 3)
    tower_box = (tower[0] - 3, tower[1] - 3, tower[0] + 35 + 3, y_top)  # 35 mm tower + 3 mm brim
    return objects, tower_box, tower


def knob_plate(knobs, sets=8, gap=4.0, edge=1.5):
    w, d = footprint(knobs)
    objects = []
    for i in range(sets):
        col, row = divmod(i, 4)
        objects.append(place(knobs, 0, edge + col * (w + gap), BED - edge - (row + 1) * d - row * gap))
    tower = (edge + 3, edge + 3)
    return objects, (0, 0, tower[0] + 38, tower[1] + 80), tower


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slice", action="store_true")
    args = ap.parse_args()
    if args.slice and not BAMBU.is_file():
        ap.error(f"Bambu Studio not found at {BAMBU}")
    jobs = [
        ("313box_batch_top_shells_x3_A1.3mf", ENCLOSURE / "top-shell" / "313box_p5_top_shell_color_A1_project.3mf",
         three_up(load(TOP_SET), load(SCREEN_REST))),
        ("313box_batch_bottom_shells_x3_A1.3mf", LIP / "313box_p5_shell_deep35_logo_lip_A1_project.3mf",
         three_up(load(BOTTOM_SET), load(SPEAKER_BAR))),
        ("313box_batch_knobs_x32_A1.3mf", ENCLOSURE / "top-shell" / "313box_p5_small_parts_color_A1_project.3mf",
         knob_plate(load(KNOBS))),
    ]
    OUT.mkdir(exist_ok=True)
    for out_name, template, (objects, tower_box, tower_xy) in jobs:
        check(objects, tower_box)
        with TemporaryDirectory(dir=OUT) as staging:
            raw = Path(staging) / out_name
            write(objects, template, raw, raw.stem.removesuffix("_A1"), tower_xy)
            result = raw
            if args.slice:
                sliced = raw.with_name(raw.stem + ".sliced.3mf")
                completed = subprocess.run(
                    [str(BAMBU), "--slice", "0", "--export-3mf", str(sliced), str(raw)],
                    capture_output=True,
                    text=True,
                )
                if completed.returncode != 0 or not sliced.is_file():
                    print(completed.stdout[-3000:], completed.stderr[-3000:], sep="\n")
                    sys.exit(f"Bambu Studio CLI failed on {out_name} (exit {completed.returncode})")
                result = sliced
            result.replace(OUT / out_name)
        if args.slice:
            print(f"sliced {out_name}")


if __name__ == "__main__":
    main()
