#!/usr/bin/env python3
"""Bottom shell for a box whose SHIFT and LIVE switches are soldered to the underside of the board.

One special unit has its right-angle shoulder switches on the bottom of the board instead of the top.
Their buttons then point out through the bottom shell's back wall, 3.5 mm below the board, so this cuts a
flexure tab into that wall over each one (the same idea as the top shell's tabs, upside down):
  - two slots free the tab's sides, and it stops 0.4 mm under the rim, so the top shell never pins it;
  - it bends from the bottom (hinge 15.7 mm below its free end), so a press near the top pushes the button;
  - a 0.45 mm pocket over the button leaves 0.3 mm to its tip at rest (the tip reaches 0.15 mm into the wall).
Everything else is the deep shell with the back logo (313box_p5_shell_deep35_logo), unchanged, and it prints
with the same A1 + AMS lite PETG setup: shell black in slot 2, logo gray in slot 3.

Usage (from hardware/enclosure):
  python3 tools/make_shoulders_under_shell.py --slice
"""
import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh

import make_color_projects as CP
import p5_board as B

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "p5-shell"
OUT = HERE.parent / "shoulders-under"
NAME = "313box_p5_shell_deep35_logo_shoulders_under"

# p5-shell STL frame: board point (x, y) is at (x + 13, y + 231); the deep shell's rim (board top) is z = 38.1.
DX, DY, RIM = 13.0, 231.0, 38.1
BOARD_T = 1.6
WALL_IN, WALL_OUT = B.TOP_Y + 0.3 + DY, B.TOP_Y + B.SHELL_GROW + DY  # 181.3, 182.8 (measured on the STL)

TAB_W = 7.0  # SHIFT's tab ends 1.2 mm short of the power switch's opening (shell x 89.8)
SLOT = 0.6
TOP_GAP = 0.4  # tab top below the rim
HINGE_Z = 22.0  # slots run down to here: a 15.7 mm flexure, about 1% strain per press
GAP = 0.3  # tab to button tip at rest


def button():
    """Button centre height and tip in shell coordinates, for a switch hanging under the board."""
    d, zc, tip = B.SHOULDER_BUTTON
    return d, RIM - BOARD_T - zc, tip + DY


def to_manifold(t):
    return Manifold(Mesh(vert_properties=np.asarray(t.vertices, np.float32), tri_verts=np.asarray(t.faces, np.uint32)))


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def cuts():
    _, zc, tip = button()
    pocket = tip + GAP - WALL_IN
    out = []
    for gx in B.SHOULDERS.values():
        x = gx + DX
        for side in (-1, 1):
            xa = x + side * TAB_W / 2
            out.append(box(min(xa, xa + side * SLOT), max(xa, xa + side * SLOT), WALL_IN - 1, WALL_OUT + 1, HINGE_Z, RIM + 1))
        out.append(box(x - TAB_W / 2, x + TAB_W / 2, WALL_IN - 1, WALL_OUT + 1, RIM - TOP_GAP, RIM + 1))
        if pocket > 0:
            out.append(box(x - 2.5, x + 2.5, WALL_IN - 1, WALL_IN + pocket, zc - 2.0, zc + 2.0))
    u = out[0]
    for c in out[1:]:
        u = u + c
    return u


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=Path, default=SRC, help="folder with 313box_p5_shell_deep35_logo{,_inlay}.stl")
    ap.add_argument("--template", type=Path, default=CP.TEMPLATE)
    ap.add_argument("--stock", type=Path, default=CP.STOCK)
    ap.add_argument("--slice", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)

    shell = trimesh.load(args.src / "313box_p5_shell_deep35_logo.stl", force="mesh")
    inlay = trimesh.load(args.src / "313box_p5_shell_deep35_logo_inlay.stl", force="mesh")
    m = to_manifold(shell) - cuts()
    mesh = m.to_mesh()
    out = trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts), process=True)
    shell_p, inlay_p = OUT / f"{NAME}.stl", OUT / f"{NAME}_inlay.stl"
    out.export(shell_p)
    inlay.export(inlay_p)
    back = trimesh.load(shell_p, force="mesh")
    print(f"{shell_p.name}: watertight={back.is_watertight}, removed {shell.volume - back.volume:.1f} mm3")
    if not back.is_watertight:
        sys.exit("shell is not watertight")

    CP.TEMPLATE, CP.STOCK = args.template, args.stock
    project = OUT / f"{NAME}_A1_project.3mf"
    CP.project([(str(shell_p), 2), (str(inlay_p), 3)], project, NAME)
    if args.slice:
        sliced = project.with_name(project.stem + ".sliced.3mf")
        r = subprocess.run([str(CP.BAMBU), "--slice", "0", "--export-3mf", str(sliced.resolve()), str(project.resolve())],
                           capture_output=True, text=True)
        if r.returncode != 0 or not sliced.exists():
            print(r.stdout[-3000:], r.stderr[-3000:], sep="\n")
            sys.exit(f"Bambu Studio CLI failed (exit {r.returncode}); slice {project.name} by hand")
        sliced.replace(project)
        print(f"sliced {project.name}")


if __name__ == "__main__":
    main()
