#!/usr/bin/env python3
"""The Bombest bomb logo as clean vector geometry, rebuilt from the 313 Box P5 PCB silkscreen.

No source file for the logo was found, so the proportions here were measured off a photo of the
rev A board (ring edges along rays from the centre, cut angles around each ring). Units are the
outer ring radius R = 1; y points up; angles are counter-clockwise from +x.

Shapes:
  disc            r 0 .. 0.34
  middle ring     r 0.45 .. 0.68, one cut at 180 deg
  outer ring      r 0.79 .. 1.00, cuts at 144, 231 and 324 deg
  fuse cap        block on the 48 deg axis, r 0.80 .. 1.15, 0.34 wide
  fuse            thin neck to the spark
  spark           8-point star centred at r 1.42 on the same axis

Run it to write the vector copy:
  python3 bombest_logo.py            # writes ../logo/bombest_logo.svg (40 mm across the rings)
"""
import math
from pathlib import Path

from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

DISC_R = 0.34
MID = (0.45, 0.68)
OUTER = (0.79, 1.00)
OUTER_CUTS = (144.0, 231.0, 324.0)
OUTER_CUT_W = 0.08
MID_CUTS = (180.0,)
MID_CUT_W = 0.05
AXIS = 48.0  # fuse direction, degrees
CAP = (0.80, 1.15, 0.34)  # r from, r to, width
NECK = (1.10, 1.34, 0.07)
SPARK_AT, SPARK_OUT, SPARK_IN, SPARK_POINTS = 1.42, 0.25, 0.10, 8
RES = 96  # segments per quarter circle


def _ring(r0, r1):
    return Point(0, 0).buffer(r1, RES).difference(Point(0, 0).buffer(r0, RES))


def _radial_bar(angle, r0, r1, width):
    bar = box(r0, -width / 2, r1, width / 2)
    return affinity.rotate(bar, angle, origin=(0, 0))


def _spark():
    pts = []
    for i in range(SPARK_POINTS * 2):
        r = SPARK_OUT if i % 2 == 0 else SPARK_IN
        a = math.radians(AXIS + i * 180.0 / SPARK_POINTS)
        pts.append((r * math.cos(a), r * math.sin(a)))
    c = math.radians(AXIS)
    return affinity.translate(Polygon(pts), SPARK_AT * math.cos(c), SPARK_AT * math.sin(c))


def logo(radius=1.0):
    """The logo as one shapely (Multi)Polygon, outer ring radius = `radius`, centred on the rings."""
    outer = _ring(*OUTER)
    for a in OUTER_CUTS:
        outer = outer.difference(_radial_bar(a, 0, 1.2, OUTER_CUT_W))
    mid = _ring(*MID)
    for a in MID_CUTS:
        mid = mid.difference(_radial_bar(a, 0, 1.2, MID_CUT_W))
    cap = _radial_bar(AXIS, CAP[0], CAP[1], CAP[2]).buffer(-0.03).buffer(0.03, RES // 4)
    neck = _radial_bar(AXIS, NECK[0], NECK[1], NECK[2])
    shape = unary_union([Point(0, 0).buffer(DISC_R, RES), mid, outer, cap, neck, _spark()])
    return affinity.scale(shape, radius, radius, origin=(0, 0))


def to_svg_paths(geom, flip_y=True):
    """SVG path data for a (Multi)Polygon. SVG y points down, so y is flipped by default."""
    s = -1 if flip_y else 1
    polys = getattr(geom, "geoms", [geom])
    out = []
    for p in polys:
        for ring in [p.exterior, *p.interiors]:
            xy = list(ring.coords)
            d = "M" + " L".join(f"{x:.3f},{s * y:.3f}" for x, y in xy) + " Z"
            out.append(d)
    return " ".join(out)


def write_svg(geom, path, fill="#000000", margin=1.0):
    x0, y0, x1, y1 = geom.bounds
    w, h = x1 - x0 + 2 * margin, y1 - y0 + 2 * margin
    d = to_svg_paths(geom)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.2f}mm" height="{h:.2f}mm" '
        f'viewBox="{x0 - margin:.3f} {-y1 - margin:.3f} {w:.3f} {h:.3f}">\n'
        f'  <path fill="{fill}" fill-rule="evenodd" d="{d}"/>\n</svg>\n'
    )
    Path(path).write_text(svg)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent.parent / "logo" / "bombest_logo.svg"
    out.parent.mkdir(exist_ok=True)
    write_svg(logo(20.0), out)
    print(f"wrote {out}")
