#!/usr/bin/env python3
"""Make the P5 shell deeper so more fits under the board.

The shell is a tray: floor top at z = 1.5 mm, board bosses top at z = 20.4 mm,
wall top at z = 22.0 mm (the board's top face sits flush with the wall).
Stock clearance under the board is 20.4 - 1.5 = 18.9 mm.

How it works: every vertex above CUT_Z moves up by `extra` mm. At CUT_Z only
vertical faces cross (walls, board bosses, snap posts), so they stretch and stay
straight. Everything tied to the board moves with it: the board bosses and their
screw holes, the wall openings for the connectors, the gesture-sensor snap posts.

Two kinds of floor parts must NOT grow, so their vertices are left alone:
  - the 8 screw bosses for the battery hatch lids (top at 11.4 mm), so the lid
    screws still fit;
  - the 4 motion-sensor corner locators (top at 4.5 mm).
The floor itself (grille recess, hatch recesses) is below CUT_Z and never moves.

Usage:
  python3 deepen_shell.py --clearance 35
  python3 deepen_shell.py --clearance 35 --src ../p5-shell/313box_p5_shell.stl
"""
import argparse
import struct
from pathlib import Path

CUT_Z = 3.0
FLOOR_TOP = 1.5
BOSS_TOP = 20.4

# XY boxes (min x, max x, min y, max y) of floor parts that stay put.
# Measured from 313box_p5_shell.stl; padded 0.3 mm. Nothing else sits inside them.
PAD = 0.3
FLOOR_ANCHORED = [
    # battery hatch lid screw bosses
    (63.0, 69.0, 118.0, 124.0), (86.0, 92.0, 118.0, 124.0),
    (63.0, 69.0, 88.0, 94.0), (86.0, 92.0, 88.0, 94.0),
    (164.0, 170.0, 118.0, 124.0), (187.0, 193.0, 118.0, 124.0),
    (164.0, 170.0, 88.0, 94.0), (187.0, 193.0, 88.0, 94.0),
    # motion-sensor corner locators
    (143.4, 148.5, 131.5, 136.6), (159.3, 164.4, 131.5, 136.6),
    (143.4, 148.5, 108.0, 113.1), (159.3, 164.4, 108.0, 113.1),
]


def anchored(x, y):
    return any(
        x0 - PAD <= x <= x1 + PAD and y0 - PAD <= y <= y1 + PAD
        for x0, x1, y0, y1 in FLOOR_ANCHORED
    )


def read_stl(path):
    data = path.read_bytes()
    count = struct.unpack("<I", data[80:84])[0]
    if len(data) != 84 + count * 50:
        raise SystemExit(f"{path} is not a binary STL (size does not match {count} triangles)")
    return [struct.unpack("<12f", data[84 + i * 50 : 84 + i * 50 + 48]) for i in range(count)]


def write_stl(path, tris, header):
    out = bytearray(header.ljust(80, b" ")[:80])
    out += struct.pack("<I", len(tris))
    for t in tris:
        out += struct.pack("<12fH", *t, 0)
    path.write_bytes(bytes(out))


def deepen(tris, extra):
    moved = []
    for t in tris:
        v = list(t)
        for k in range(3):
            x, y, z = v[3 + 3 * k : 6 + 3 * k]
            if z > CUT_Z and not anchored(x, y):
                v[5 + 3 * k] = z + extra
        moved.append(v)
    return moved


def main():
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clearance", type=float, required=True, help="mm from floor top to board bottom")
    ap.add_argument("--src", type=Path, default=here.parent / "p5-shell" / "313box_p5_shell.stl")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    stock = BOSS_TOP - FLOOR_TOP
    extra = args.clearance - stock
    if extra < 0:
        raise SystemExit(f"clearance must be at least the stock {stock:.1f} mm")
    out = args.out or args.src.with_name(f"313box_p5_shell_deep{args.clearance:g}.stl")

    tris = read_stl(args.src)
    # Guard: the cut must only cross vertical faces, or the stretch would skew them.
    for t in tris:
        zs = (t[5], t[8], t[11])
        if min(zs) < CUT_Z < max(zs) and abs(t[2]) > 0.01:
            raise SystemExit(f"non-vertical face crosses z={CUT_Z}; pick another cut height")

    write_stl(out, deepen(tris, extra), f"313box p5 shell, {args.clearance:g} mm under board".encode())
    print(f"{out.name}: +{extra:.1f} mm, height {22.0 + extra:.1f} mm, clearance {args.clearance:g} mm")


if __name__ == "__main__":
    main()
