#!/usr/bin/env python3
"""Bottom shells with a lip the top shell slots into, and one for the unit with SHIFT and LIVE under the board.

Both start from the deep shell with the back logo (p5-shell/313box_p5_shell_deep35_logo) and add a lip: a 2.5 mm
collar round the rim, outside the outline, that the top shell's skirt slots into with four small bumps that hold it
without screws (gaps in the collar over the SHIFT and LIVE tabs). Writes bottom-lip/ (every unit) and
shoulders-under/ (the special unit).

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

# Lip: a collar round the rim, outside the outline, that the top shell's skirt slots into. It holds the top in
# place without screws: a snug 0.15 mm gap all round plus four ramped bumps that press 0.15 mm into the skirt.
LIP_H = 2.5  # above the rim
LIP_W = 1.2
LIP_CLEAR = 0.15  # skirt to collar, each side (PETG)
LIP_LEAD = 0.5  # 45 degree lead-in on the collar's inner top edge
BUMP = 0.3  # bumps stand this far in from the collar (0.15 mm into the skirt)
BUMP_Y = (-80.0, -120.0)  # board y of the bumps on the left and right walls
BASE_H = 1.5  # the collar's foot on the wall's outside, under the rim, with a 45 degree underside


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


def outline():
    """Bottom shell outline (board grown 1.8 mm) in shell coordinates."""
    import make_top_shell as T
    from manifold3d import OpType

    T._ADD = OpType.Add
    return T, T.outline().translate((DX, DY))


def lip():
    """Collar, its tapered foot and the hold bumps, with gaps over the SHIFT and LIVE tabs."""
    T, o = outline()
    off = T.off
    reach = LIP_CLEAR + LIP_W
    parts = [T.prism(off(o, reach) - off(o, LIP_CLEAR), RIM - 0.01, RIM + LIP_H),
             T.prism(off(o, reach) - off(o, -0.5), RIM - BASE_H, RIM + 0.01)]
    steps = round(reach / 0.2)
    for i in range(1, steps + 1):  # 45 degree underside, 0.2 mm steps (one layer each)
        z1 = RIM - BASE_H - 0.2 * (i - 1)
        parts.append(T.prism(off(o, reach - 0.2 * i) - off(o, -0.5), z1 - 0.2, z1 + 0.01))
    collar = T.union(parts)
    # lead-in on the inner top edge
    collar = collar - T.prism(off(o, LIP_CLEAR + LIP_LEAD / 2), RIM + LIP_H - LIP_LEAD, RIM + LIP_H + 1)
    collar = collar - T.prism(off(o, LIP_CLEAR + LIP_LEAD), RIM + LIP_H - LIP_LEAD / 2, RIM + LIP_H + 1)
    # bumps on the left and right walls, ramped at the top so the skirt slides over them
    x_left, x_right = 50.0 - B.SHELL_GROW - LIP_CLEAR + DX, 180.0 + B.SHELL_GROW + LIP_CLEAR + DX
    bumps = []
    for y in BUMP_Y:
        for x, inward in ((x_left, 1), (x_right, -1)):
            yy = y + DY
            xa, xb = sorted((x - inward * 0.3, x + inward * BUMP))
            xc, xd = sorted((x - inward * 0.3, x + inward * 0.01))
            bumps.append(Manifold.batch_hull([box(xa, xb, yy - 2, yy + 2, RIM + 0.4, RIM + 1.3),
                                             box(xc, xd, yy - 2, yy + 2, RIM + LIP_H - 0.31, RIM + LIP_H - 0.3)]))
    collar = collar + T.union(bumps)
    # gaps over the SHIFT and LIVE tabs (the top shell's, and this shell's on the special unit)
    for gx in B.SHOULDERS.values():
        x = gx + DX
        collar = collar - box(x - TAB_W / 2 - SLOT - 1.0, x + TAB_W / 2 + SLOT + 1.0, WALL_IN - 3, WALL_OUT + 5, RIM - 10, RIM + 10)
    return collar


def build(shell, with_tabs):
    m = to_manifold(shell)
    if with_tabs:
        m = m - cuts()
    m = m + lip()
    mesh = m.to_mesh()
    tris = np.asarray(mesh.tri_verts, dtype=np.int64)
    remap = np.arange(len(mesh.vert_properties))
    remap[np.asarray(mesh.merge_from_vert, dtype=np.int64)] = np.asarray(mesh.merge_to_vert, dtype=np.int64)
    return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], remap[tris], process=False)


def write(shell, inlay, out_dir, name, args):
    out_dir.mkdir(exist_ok=True)
    shell_p, inlay_p = out_dir / f"{name}.stl", out_dir / f"{name}_inlay.stl"
    shell.export(shell_p)
    inlay.export(inlay_p)
    back = trimesh.load(shell_p, force="mesh")
    print(f"{shell_p.name}: {back.extents.round(1).tolist()} mm, watertight={back.is_watertight}")
    if not back.is_watertight:
        sys.exit(f"{shell_p.name} is not watertight")
    project = out_dir / f"{name}_A1_project.3mf"
    CP.project([(str(shell_p), 2), (str(inlay_p), 3)], project, name)
    if args.slice:
        sliced = project.with_name(project.stem + ".sliced.3mf")
        r = subprocess.run([str(CP.BAMBU), "--slice", "0", "--export-3mf", str(sliced.resolve()), str(project.resolve())],
                           capture_output=True, text=True)
        if r.returncode != 0 or not sliced.exists():
            print(r.stdout[-3000:], r.stderr[-3000:], sep="\n")
            sys.exit(f"Bambu Studio CLI failed (exit {r.returncode}); slice {project.name} by hand")
        sliced.replace(project)
        print(f"sliced {project.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=Path, default=SRC, help="folder with 313box_p5_shell_deep35_logo{,_inlay}.stl")
    ap.add_argument("--template", type=Path, default=CP.TEMPLATE)
    ap.add_argument("--stock", type=Path, default=CP.STOCK)
    ap.add_argument("--slice", action="store_true")
    args = ap.parse_args()
    CP.TEMPLATE, CP.STOCK = args.template, args.stock
    shell = trimesh.load(args.src / "313box_p5_shell_deep35_logo.stl", force="mesh")
    inlay = trimesh.load(args.src / "313box_p5_shell_deep35_logo_inlay.stl", force="mesh")
    # the special unit: tabs for the shoulder switches under the board, and the lip
    write(build(shell, with_tabs=True), inlay, OUT, NAME, args)
    # every other unit: the same deep logo shell with just the lip
    write(build(shell, with_tabs=False), inlay, HERE.parent / "bottom-lip", "313box_p5_shell_deep35_logo_lip", args)


if __name__ == "__main__":
    main()
