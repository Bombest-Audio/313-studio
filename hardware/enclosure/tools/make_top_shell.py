#!/usr/bin/env python3
"""Generate the 313 Box top shell (with print-in-place key caps), the knob caps and a fit coupon.

All geometry comes from tools/p5_board.py (Gerbers, placement file, datasheets). Edit the
parameters below, run this, then build the A1 projects with tools/make_a1_project.py.

Frame while modelling: the Gerbers' x/y, z = 0 on the board's top face, z up ("box frame").
The top shell sits on the bottom shell's rim, which is flush with the board's top face.

How the shell goes together:
  - Lid plate LID thick, its top at LID_TOP above the board. Skirt wall WALL thick on the bottom
    shell's rim, same outline (board grown 1.8 mm), so the two shells meet flush.
  - 4 bosses come down onto the board around the M3 holes. A screw goes in from the top, through
    the boss and the board, into the bottom shell's boss (2.49 mm pilot, 9 mm deep).
  - Pads and face keys are caps printed in place inside guide sleeves under the lid. Each cap has
    capture tabs below its sleeve, so it cannot fall out, and a square post the size of the switch that rests on its
    plunger. The caps print flush with the lid; on the box the plunger lifts each one KEY_LIFT, so the
    keys stand up from the face.
  - The OLED module sits in a cradle (4 walls round its PCB) under a framed window. Its socket holds
    its top edge; a separate screen rest standing on the board carries its bottom edge.
  - Knob caps are separate; they press onto the bare D shafts.

Printing: the shell prints upside down (lid top on the plate), so every overhang is 45 degrees or a
short bridge and nothing needs supports. Knobs print upright.

Usage (from hardware/enclosure):
  python3 tools/make_top_shell.py            # writes top-shell/*.stl
  python3 tools/make_top_shell.py --clear 0.35   # looser print-in-place gaps (PETG)
"""
import argparse
import math
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import CrossSection, FillRule, JoinType, Manifold
from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath

import p5_board as B

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "top-shell"
FONT = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"
SEG = 96  # circle segments

# ---- shell ----------------------------------------------------------------------------------
LID_TOP = 16.4  # lid top above the board. OLED glass top is at 8.5 + 2.54 + 1.6 + 1.4 = 14.04
LID = 2.0  # lid thickness, so the underside is 0.36 mm above the glass
WALL = 1.5  # skirt wall, same as the bottom shell
EDGE_CHAMFER = 1.0  # outer top edge
# ---- screws (M3 x 20, pan or socket head) -----------------------------------------------------
BOSS_D = 7.5
SCREW_CLEAR_D = 3.4
HEAD_D = 6.4  # counterbore for a head up to 6 mm
SEAT_Z = 10.4  # head seat above the board: M3 x 20 -> 20 - 10.4 - 1.6 = 8.0 mm into the 9 mm pilot
# ---- keys -----------------------------------------------------------------------------------
CLEAR = 0.4  # print-in-place gap, cap to sleeve, each side. PETG fuses tighter gaps than PLA (0.3 is enough there)
PAD_CAP = (8.2, 6.2, 1.0)  # w, h, corner radius. Pitch is 10 x 8 mm, so the webs are 1.2 mm
FACE_CAP_D = 9.0
SLEEVE_WALL = 1.2
SLEEVE_DEPTH = 4.0  # guide below the lid underside: cap guided over LID + SLEEVE_DEPTH = 6 mm
CAP_CHAMFER = 0.4  # cap top edge and hole top edge: a V groove round each cap (leaves 0.2 mm of lid between pads)
TAB_GAP = 0.4  # sleeve bottom to the top of the tab at the cap wall, on the box (cap resting on its switch)
KEY_LIFT = 1.2  # how far the keys stand up from the face on the box. They print flush; the post is this much
                # longer, so the plunger lifts the cap when the top goes on. In the print the tab sits
                # TAB_GAP + KEY_LIFT under the sleeve.
TAB_OUT = 0.8  # tab reach past the cap wall (0.5 mm past the sleeve hole)
TAB_H = 1.6  # tab height (45 degree top + vertical edge)
POST = 6.0  # square post, the size of the 6 x 6 mm switch body. Only the 3.5 mm plunger (5.0 mm tall) touches it:
           # the body top is 3.5 mm, 1.5 mm below, so a 0.25 mm press never reaches the body
# ---- screen ---------------------------------------------------------------------------------
# The screen module's size, pin offset and pixel position are the common module's numbers and clones vary, so
# these tolerate the spread instead of needing a test print:
#  - window 1.4 mm round the pixels each way (still inside the 34.5 x 23 mm glass), so a pixel area up to
#    1.4 mm off still shows whole;
#  - cradle walls 1.5 mm off the PCB: the socket locates the module, the walls only guard it, and a module up
#    to 38.4 x 36.5 mm fits;
#  - a 0.6 mm relief over the module in the lid's underside: glass up to 15.0 mm above the board fits (nominal
#    14.24 on the rest), so a taller header doesn't press the glass on the lid.
WINDOW = (32.2, 17.6, 0.8)
WINDOW_CHAMFER = 1.0
CRADLE_CLEAR = 1.5  # module PCB to cradle wall, each side
GLASS_RELIEF = 0.6  # pocket in the lid's underside over the whole module
CRADLE_WALL = 1.2
CRADLE_OVERLAP = 0.6  # cradle walls stop this far above the module PCB's bottom face: they hold 1.0 mm of its edge
PIN_POCKET = (12.5, 4.0, 1.2)  # w, h, depth up into the lid over the module's header pins
# ---- other openings -------------------------------------------------------------------------
KNOB_HOLE_D = 10.5
LED_HOLE_D = 3.2
# SHIFT / LIVE: a flexure tab cut in the skirt over each right-angle switch. Two slots free it at the sides and
# underneath; it bends from the top, so a press on its lower half pushes the switch's actuator inward.
SHOULDER_TAB_W = 8.0
SHOULDER_SLOT = 0.6
SHOULDER_HINGE_Z = 13.8  # slots run up to here (0.6 mm under the lid): a 10.5 mm long, 1.5 mm thick flexure
SHOULDER_LIFT = 0.4  # tab bottom above the bottom shell's rim, so it moves freely
# The button tip reaches 0.15 mm past the wall's inner face (p5_board.SHOULDER_BUTTON), so each tab gets a
# pocket over the button that leaves SHOULDER_GAP to the tip. A tip that stopped short would get a rib instead.
SHOULDER_TIP_Y = B.SHOULDER_BUTTON[2]
SHOULDER_GAP = 0.3  # tab to button tip at rest; a press moves the tab gap + 0.25 mm switch travel
SHOULDER_CONTACT_Z = (B.SHOULDER_BUTTON[1] - 2.0, B.SHOULDER_BUTTON[1] + 2.0)  # 4 mm band round the 3 mm button
SENSE_WINDOW = False  # cut the lid over the board's SENSE window (no hand sensor on event boxes)
LABEL_CAP = 3.0  # cap height, mm
# ---- knob caps ------------------------------------------------------------------------------
KNOB_D = 15.0  # TONE and DECAY are 17 mm apart
KNOB_H = 15.0
HUB_D = 8.6
HUB_H = 4.0  # hub drops into the lid hole; skirt cone above it
BORE_D = 6.1  # D bore along the whole depth; PETG holes print about 0.1-0.15 mm small: a light press on 5.9-6.0
BORE_FLAT = 4.6
BORE_DEPTH = 10.5  # the 45 degree roof peaks 1.2 mm under the top dish. Push the knob on until it clears
                   # the lid by about 1 mm; the bore takes a shaft tip anywhere from 18 to 23.5 mm above the
                   # board. (Shaft tip height above the board is not measured yet.)
LEAD_IN = 1.0  # round entry at the bottom of the bore
KNOB_SEAT = 13.0  # hub bottom above the board when the skirt clears the lid by 0.6 mm (renders)
FLUTES = 20


# ---- 2D/3D helpers --------------------------------------------------------------------------
def poly(points):
    return CrossSection([np.asarray(points, float)], FillRule.NonZero)  # either winding


def off(cs, d):
    """Round offset. simplify() drops the repeated points offset() can leave, which would
    otherwise turn into coincident vertices and break the STL."""
    return cs.offset(d, JoinType.Round, 2, SEG).simplify(1e-3)


def rrect(w, h, r, cx=0.0, cy=0.0):
    return off(CrossSection.square((w - 2 * r, h - 2 * r), True), r).translate((cx, cy))


def circle(d, cx=0.0, cy=0.0):
    return CrossSection.circle(d / 2, SEG).translate((cx, cy))


def prism(cs, z0, z1):
    return Manifold.extrude(cs, z1 - z0).translate((0, 0, z0))


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube((x1 - x0, y1 - y0, z1 - z0)).translate((x0, y0, z0))


def union(parts):
    return Manifold.batch_boolean(list(parts), _ADD)


def cyl(d, z0, z1, cx, cy, d_top=None):
    return Manifold.cylinder(z1 - z0, d / 2, (d_top or d) / 2, SEG).translate((cx, cy, z0))


def hole_with_chamfer(cs, z0, z_top, chamfer):
    """Cut shape for a convex hole through to z_top, opened by a 45 degree chamfer at the top."""
    straight = prism(cs, z0, z_top + 1)
    if chamfer <= 0:
        return straight
    cone = Manifold.batch_hull([prism(cs, z_top - chamfer, z_top - chamfer + 0.001), prism(off(cs, chamfer), z_top, z_top + 1)])
    return straight + cone


def text_cs(text, size, x, y, align="center"):
    path = TextPath((0, 0), text, size=size * 1.38, prop=FontProperties(fname=FONT))  # DIN cap height ~0.72 em
    polys = [p for p in path.to_polygons() if len(p) > 2]
    cs = CrossSection([np.asarray(p, float) for p in polys], FillRule.EvenOdd)
    (x0, y0), (x1, y1) = cs.bounds()[:2], cs.bounds()[2:]
    dx = {"center": -(x0 + x1) / 2, "left": -x0, "right": -x1}[align]
    return cs.translate((x + dx, y - (y0 + y1) / 2))


_ADD = None  # set in main (OpType.Add)


# ---- top shell ------------------------------------------------------------------------------
def outline():
    return off(poly(B.OUTLINE), B.SHELL_GROW)


def shoulder_wall_y():
    """Inner and outer face of the skirt along the top edge, board y."""
    out = B.TOP_Y + B.SHELL_GROW
    return out - WALL, out


def sleeve_bottom():
    return LID_TOP - LID - SLEEVE_DEPTH


def oled_frame():
    px, py = B.OLED_PIN_ROW
    top = py + B.OLED_PIN_TO_TOP
    mod_c = (px, top - B.OLED_PCB[1] / 2)
    act_c = (px, top - B.OLED_ACTIVE_FROM_TOP)
    return mod_c, act_c


# Keeper: the caps' tabs only stop a cap going up, so with the top off the box a cap could drop out underneath.
# A thin grid under the pads, and a ring under each side key, hung from the guides on small legs, catches the
# tabs from below. Each cap still moves on its own; the keeper sits KEEPER_GAP under the tabs as printed, and
# KEEPER_GAP + KEY_LIFT on a box that's together (the switch holds the cap up), so it never touches a cap there.
KEEPER_GAP = 0.8  # tab bottom to keeper (also what the first keeper layer bridges over in the print)
KEEPER_T = 1.0
KEEPER_LEG = 1.6  # leg diameter
POST_CLEAR = 0.5  # post to keeper opening, each side


def keeper():
    zs = sleeve_bottom()
    z_tab_bot = zs - TAB_GAP - KEY_LIFT - TAB_H  # as printed (cap flush)
    z1 = z_tab_bot - KEEPER_GAP
    z0 = z1 - KEEPER_T
    w, h, r = PAD_CAP
    reach = CLEAR + SLEEVE_WALL
    xs = sorted(B.PAD_X)
    ys = sorted(B.PAD_Y)
    x0, x1 = xs[0] - w / 2 - reach, xs[-1] + w / 2 + reach
    y0, y1 = ys[0] - h / 2 - reach, ys[-1] + h / 2 + reach
    hole = POST + 2 * POST_CLEAR
    grid = rrect(x1 - x0, y1 - y0, 1.0, (x0 + x1) / 2, (y0 + y1) / 2)
    for x, y in B.PADS:
        grid = grid - rrect(hole, hole, 0.5, x, y)
    parts = [prism(grid, z0, z1)]
    # legs at every corner where four pads meet, and along the edges, inside the guides' footprint
    gx = [xs[0] - 5.0] + [(a + b) / 2 for a, b in zip(xs, xs[1:])] + [xs[-1] + 5.0]
    gy = [ys[0] - 4.4] + [(a + b) / 2 for a, b in zip(ys, ys[1:])] + [ys[-1] + 4.4]
    for x in gx:
        for y in gy:
            # 1.2 x 0.8 mm: fits the 1 mm web between post openings without touching them, and stays clear of
            # the caps' corners and tabs and of the notch wall
            parts.append(box(x - 0.6, x + 0.6, y - 0.4, y + 0.4, z0 + 0.3, zs + 0.01))
    # side keys: a ring under each, four legs on the diagonals, clear of the cap's tab ring and of the
    # neighbouring key's
    r_leg = FACE_CAP_D / 2 + TAB_OUT + 0.4 + KEEPER_LEG / 2
    r_out = r_leg + KEEPER_LEG / 2
    r_in = POST * 0.7071 + POST_CLEAR  # clears the square post's corners
    d = r_leg * 0.7071
    for x, y in B.FACE_KEYS.values():
        parts.append(prism(circle(2 * r_out, x, y) - circle(2 * r_in, x, y), z0, z1))
        for dx, dy in ((d, d), (-d, d), (d, -d), (-d, -d)):
            parts.append(cyl(KEEPER_LEG, z0 + 0.3, zs + 0.01, x + dx, y + dy))
    return union(parts)


def shell_body():
    out = outline()
    under = LID_TOP - LID
    parts = []
    parts.append(prism(out, under, LID_TOP))
    # skirt
    parts.append(prism(out - off(out, -WALL), 0, under + 0.01))
    # screw bosses
    for x, y in B.SCREWS:
        parts.append(cyl(BOSS_D, 0, under + 0.01, x, y))
    # key sleeves
    zs = sleeve_bottom()
    w, h, r = PAD_CAP
    for x, y in B.PADS:
        parts.append(prism(off(rrect(w, h, r, x, y), CLEAR + SLEEVE_WALL), zs, under + 0.01))
    for x, y in B.FACE_KEYS.values():
        # +0.8 so the sleeves of keys 12 mm apart overlap instead of just touching (that makes a bad edge)
        parts.append(cyl(FACE_CAP_D + 2 * (CLEAR + SLEEVE_WALL) + 0.8, zs, under + 0.01, x, y))
    # SHIFT / LIVE contact rib, only when the actuator tip stops short of the wall's inner face
    y_in, _ = shoulder_wall_y()
    rib = y_in - (SHOULDER_TIP_Y + SHOULDER_GAP)
    if rib > 0:
        for x in B.SHOULDERS.values():
            parts.append(box(x - 2.5, x + 2.5, y_in - rib, y_in + 0.01, *SHOULDER_CONTACT_Z))
    parts.append(keeper())
    # OLED cradle
    (mx, my), _ = oled_frame()
    inner = rrect(B.OLED_PCB[0] + 2 * CRADLE_CLEAR, B.OLED_PCB[1] + 2 * CRADLE_CLEAR, 0.5, mx, my)
    ring = off(inner, CRADLE_WALL) - inner
    cradle_bottom = B.OLED_PCB_BOTTOM + CRADLE_OVERLAP
    parts.append(prism(ring, cradle_bottom, under + 0.01))
    # stepped 45 degree chamfer on the outer top edge (0.2 mm steps = layer height). Cut as rings that
    # stay near the edge, so no extra planes cross the lid where the holes are.
    steps = max(1, round(EDGE_CHAMFER / 0.2))
    rings = []
    for i in range(steps):
        z0 = LID_TOP - EDGE_CHAMFER + i * EDGE_CHAMFER / steps
        rings.append(prism(off(out, 1.0) - off(out, -(i + 1) * EDGE_CHAMFER / steps), z0, LID_TOP + 1))
    return union(parts) - union(rings)


def shell_cuts():
    under = LID_TOP - LID
    zs = sleeve_bottom()
    cuts = []
    for x, y in B.SCREWS:
        cuts.append(cyl(SCREW_CLEAR_D, -1, LID_TOP + 1, x, y))
        cuts.append(hole_with_chamfer(circle(HEAD_D, x, y), SEAT_Z, LID_TOP, 0.4))
    w, h, r = PAD_CAP
    for x, y in B.PADS:
        cuts.append(hole_with_chamfer(off(rrect(w, h, r, x, y), CLEAR), zs - 0.01, LID_TOP, CAP_CHAMFER))
    for x, y in B.FACE_KEYS.values():
        cuts.append(hole_with_chamfer(circle(FACE_CAP_D + 2 * CLEAR, x, y), zs - 0.01, LID_TOP, CAP_CHAMFER))
    for x, y in B.KNOBS.values():
        cuts.append(hole_with_chamfer(circle(KNOB_HOLE_D, x, y), under - 1, LID_TOP, 0.4))
    cuts.append(hole_with_chamfer(circle(LED_HOLE_D, *B.LED), under - 1, LID_TOP, 0.4))
    (mx, my), (ax, ay) = oled_frame()
    ww, wh, wr = WINDOW
    cuts.append(hole_with_chamfer(rrect(ww, wh, wr, ax, ay), under - 1, LID_TOP, WINDOW_CHAMFER))
    pw, ph, pd = PIN_POCKET
    px, py = B.OLED_PIN_ROW
    cuts.append(prism(rrect(pw, ph, 0.5, px, py), under - 1, under + pd))
    cradle_in = rrect(B.OLED_PCB[0] + 2 * CRADLE_CLEAR, B.OLED_PCB[1] + 2 * CRADLE_CLEAR, 0.5, mx, my)
    cuts.append(prism(off(cradle_in, -0.2), under - 1, under + GLASS_RELIEF))  # 0.2 inside the walls: no shared faces
    if SENSE_WINDOW:
        x0, x1, y0, y1 = B.SENSE_CUTOUT
        cuts.append(hole_with_chamfer(rrect(x1 - x0, y1 - y0, 1.0, (x0 + x1) / 2, (y0 + y1) / 2), under - 1, LID_TOP, 0.6))
    y_in, y_out = shoulder_wall_y()
    w, sl = SHOULDER_TAB_W, SHOULDER_SLOT
    for x in B.SHOULDERS.values():
        for side in (-1, 1):
            xa = x + side * w / 2
            cuts.append(box(min(xa, xa + side * sl), max(xa, xa + side * sl), y_in - 1, y_out + 1, -1, SHOULDER_HINGE_Z))
        cuts.append(box(x - w / 2, x + w / 2, y_in - 1, y_out + 1, -1, SHOULDER_LIFT))
        pocket = (SHOULDER_TIP_Y + SHOULDER_GAP) - y_in  # > 0: the tip reaches past the wall's inner face
        if pocket > 0:
            cuts.append(box(x - 2.5, x + 2.5, y_in - 1, y_in + pocket, *SHOULDER_CONTACT_Z))  # 5 x 4 mm
    return union(cuts)


def cap(shape_cs, tab_parts, top_z=None, lift=None):
    """One key cap as printed: chamfered top (flush with the lid unless top_z says otherwise), body through the
    sleeve, tabs, and a post that reaches `lift` below the plunger top, so the switch lifts the cap that much."""
    zt = LID_TOP if top_z is None else top_z
    lift = KEY_LIFT if lift is None else lift
    zs = sleeve_bottom()
    z_tab_bot = zs - TAB_GAP - lift - TAB_H
    top = Manifold.batch_hull([prism(shape_cs, zt - CAP_CHAMFER - 0.01, zt - CAP_CHAMFER),
                               prism(off(shape_cs, -CAP_CHAMFER), zt - 0.001, zt)])
    body = prism(shape_cs, z_tab_bot, zt - CAP_CHAMFER + 0.001)
    (x0, y0), (x1, y1) = shape_cs.bounds()[:2], shape_cs.bounds()[2:]
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    post = prism(rrect(POST, POST, 0.5, cx, cy), B.SWITCH_TOP - lift, z_tab_bot + 0.01)
    return union([top, body, post] + tab_parts(z_tab_bot))


def tab_hull(inner_cs, outer_cs, z_tab_bot):
    """45 degree capture tab: TAB_H tall at the cap wall, reaches TAB_OUT out."""
    z_top = z_tab_bot + TAB_H
    return Manifold.batch_hull([prism(inner_cs, z_top - 0.001, z_top),
                               prism(outer_cs, z_tab_bot, z_top - TAB_OUT)])


def pad_cap(x, y, top_z=None, lift=None):
    w, h, r = PAD_CAP

    def tabs(zb):
        # one tab per side (left/right), offset in y so a neighbour's tabs never face each other
        out = []
        for side, (ya, yb) in ((1, (0.3, 2.8)), (-1, (-2.8, -0.3))):
            xe = x + side * w / 2
            inner = poly([(xe - side * 0.6, y + ya), (xe, y + ya), (xe, y + yb), (xe - side * 0.6, y + yb)])
            outer = poly([(xe - side * 0.6, y + ya), (xe + side * TAB_OUT, y + ya), (xe + side * TAB_OUT, y + yb), (xe - side * 0.6, y + yb)])
            out.append(tab_hull(inner, outer, zb))
        return out

    return cap(rrect(w, h, r, x, y), tabs, top_z, lift)


def face_cap(x, y, top_z=None, lift=None):
    def tabs(zb):
        return [tab_hull(circle(FACE_CAP_D, x, y), circle(FACE_CAP_D + 2 * TAB_OUT, x, y), zb)]

    return cap(circle(FACE_CAP_D, x, y), tabs, top_z, lift)


def caps(keep=lambda x, y: True):
    parts = [pad_cap(x, y) for x, y in B.PADS if keep(x, y)]
    parts += [face_cap(x, y) for x, y in B.FACE_KEYS.values() if keep(x, y)]
    return parts


# ---- knob caps ------------------------------------------------------------------------------
def d_cut(d, flat):
    # keep x <= flat - d/2 (flat at +x)
    xf = flat - d / 2
    return circle(d) ^ CrossSection.square((d + 2, d + 2)).translate((xf - (d + 2), -(d + 2) / 2))


def knob():
    """Fluted knob, pointer at +x (same side as the shaft flat). Hub bottom at z = 0."""
    r, rh = KNOB_D / 2, HUB_D / 2
    cone_top = HUB_H + (r - rh)  # 45 degree skirt
    profile = poly([(0, 0), (rh - 0.4, 0), (rh, 0.4), (rh, HUB_H), (r, cone_top), (r, KNOB_H - 0.8),
                    (r - 0.8, KNOB_H), (r - 1.6, KNOB_H), (0, KNOB_H - 0.6)])
    body = Manifold.revolve(profile, SEG * 2)
    cuts = []
    for i in range(FLUTES):
        a = (i + 0.5) * 2 * math.pi / FLUTES
        cuts.append(cyl(1.8, cone_top + 0.8, KNOB_H + 1, (r + 0.35) * math.cos(a), (r + 0.35) * math.sin(a)))
    cuts.append(box(r - 0.6, r + 1, -0.5, 0.5, cone_top + 0.8, KNOB_H + 1))  # pointer line down the side
    # bore: short round lead-in, then D to the top, with a 45 degree roof so it prints without a bridge
    cuts.append(cyl(BORE_D + 0.3, -1, LEAD_IN, 0, 0))
    cuts.append(cyl(BORE_D + 1.1, -1, 0.4, 0, 0, BORE_D + 0.3))  # chamfer
    cuts.append(prism(d_cut(BORE_D, BORE_FLAT), LEAD_IN - 0.2, BORE_DEPTH))
    roof_r = BORE_D / 2 - 0.05  # starts a little inside the D part so no surfaces or edges coincide
    cuts.append(Manifold.cylinder(roof_r, roof_r, 0, SEG).translate((0, 0, BORE_DEPTH - 0.3)) ^ prism(d_cut(BORE_D - 0.1, BORE_FLAT - 0.1), BORE_DEPTH - 1, BORE_DEPTH + 4))
    return body - union(cuts)


POINTER = (1.6, 0.9, 1.3)  # starts this far from the centre, width, depth below the knob's top edge


def knob_parts():
    """(body, pointer): the knob and the pointer line on its top, for a two-colour print.

    The pointer fills a groove in the top, so its colour is only in the last few layers."""
    k = knob()
    r0, w, d = POINTER
    groove = box(r0, KNOB_D / 2 + 1, -w / 2, w / 2, KNOB_H - d, KNOB_H + 1)
    return k - groove, k ^ groove


def knob_single():
    """One-colour knob: the pointer is a groove."""
    body, _ = knob_parts()
    return body


def shaft_gauge():
    """Bar with D holes 5.9 / 6.0 / 6.1 / 6.2 (1-4 notches). Pick the one that grips; set BORE_D to it."""
    sizes = (5.9, 6.0, 6.1, 6.2)
    bar = prism(rrect(50, 13, 2), 0, 5)
    cuts = []
    for i, d in enumerate(sizes):
        x = -18.75 + i * 12.5
        cuts.append(prism(d_cut(d, BORE_FLAT + (d - BORE_D)).translate((x, 1.0)), -1, 6))
        for k in range(i + 1):
            cuts.append(box(x - (i * 1.6) / 2 + k * 1.6 - 0.4, x - (i * 1.6) / 2 + k * 1.6 + 0.4, -7, -5.3, -1, 6))
    return bar - union(cuts)


# ---- raised caps (separate) -------------------------------------------------------------------
# Only for tops printed before the keeper (commit dfff542 or earlier), whose caps sit flush: the same caps,
# KEY_RAISE taller, printed on their own and fitted from below. Newer tops raise their own caps (KEY_LIFT).
# On those old tops a flush cap pushes down through its hole and drops out underneath; a raised cap goes in
# from underneath the same way and its tabs catch under the guide. The switch below holds it up, as before.
KEY_RAISE = 1.2  # how far the keys stand up from the face
CAP_SPARES = (2, 1)  # extra pad and round caps


def raised_caps():
    """16 + 2 pad caps and 6 + 1 round caps, KEY_RAISE taller, top down for printing (on the plate's grain)."""
    zt = LID_TOP + KEY_RAISE
    flip = lambda m: m.rotate((180, 0, 0))  # noqa: E731 (top onto the plate)
    pads = [flip(pad_cap(0, 0, zt, lift=0)) for _ in range(16 + CAP_SPARES[0])]  # tops before the keeper: no lift
    keys = [flip(face_cap(0, 0, zt, lift=0)) for _ in range(6 + CAP_SPARES[1])]
    out = []
    for i, c in enumerate(pads):
        out.append(c.translate(((i % 6) * 13.0, (i // 6) * 11.0, 0)))
    for i, c in enumerate(keys):
        out.append(c.translate((i * 13.0 - 6.5 * 0, 3 * 11.0 + 3.0, 0)))
    whole = union(out)
    return whole.translate((0, 0, -whole.bounding_box()[2]))


# ---- screen rest ----------------------------------------------------------------------------
REST_LIFT = 0.2  # rest top above the nominal module PCB bottom: it carries the module, a hair of preload
REST_DEPTH = 3.7  # front to back, under the module's bottom strip
REST_SLOT = (3.0, 2.5)  # width, height of the slots over the Pico socket's solder tails


def screen_rest():
    """Bar standing on the board under the OLED module's bottom edge (the socket holds the top edge).

    Box frame. Slots straddle the two columns of Pico solder tails, which also keep it from sliding
    sideways. Its back face stays 0.8 mm clear of the lowest amp-header (J4) pin. With the lid on, the
    module is held between the rest and the lid underside (0.16 mm play).
    """
    (mx, my), _ = oled_frame()
    bottom = my - B.OLED_PCB[1] / 2
    y0 = bottom + 0.2
    y1 = min(y0 + REST_DEPTH, B.J4_LOWEST_PIN_Y - 1.2)
    w = B.OLED_PCB[0] - 3.0
    top = B.OLED_PCB_BOTTOM + REST_LIFT
    bar = box(mx - w / 2, mx + w / 2, y0, y1, 0, top)
    sw, sh = REST_SLOT
    slots = [box(x - sw / 2, x + sw / 2, y0 - 1, y1 + 1, -1, sh) for x in B.PICO_PIN_X]
    return bar - union(slots)


# ---- colour: Graphite and amber -------------------------------------------------------------
# The lid prints face down, so a colour that only has to show on top needs only the first layers:
# the pad tops, the side-key tops and the highlight are COLOR_DEPTH deep; everything under them is
# shell colour. That keeps the colour swaps to the first 3 layers instead of every layer.
COLOR_DEPTH = 0.6  # 3 layers at 0.2 mm
RING_EXTRA = 0.7  # highlight ring: how far it reaches past the outer edge of each hole's bevel on the lid top.
# Between pads it must reach past the neighbouring hole wall (1.4 mm from a cap), or a 0.1 mm sliver is left.
ENGRAVE = 0.4  # one-colour print: the highlight is engraved this deep instead
COLORS = {  # part: (AMS lite slot, filament, approximate colour)
    # Two spools, in the same AMS lite slots as the PETG bottom shell with the back logo (2 black, 3 gray).
    # Black case, pads and side keys; gray rings round every key, gray knob numbers, bars and the 313 mark.
    "shell": (2, "Bambu PETG Basic Black", "#1B1B1B"),
    "pads": (2, "Bambu PETG Basic Black", "#1B1B1B"),
    "keys": (2, "Bambu PETG Basic Black", "#1B1B1B"),
    "highlight": (3, "Bambu PETG Basic Gray", "#8E9089"),
}


# The 313 mark (hardware/enclosure/mark-spec.md): upright 313 in a box too short for it, so the numerals
# break out of the top and bottom. Sizes below are fractions of the cap height, as in the spec.
MARK_C = (115.0, -89.5)  # between the screen window and the pad grid, on the box's centre line
MARK_CAP = 13.0  # "313" cap height, mm
MARK_TRACK = 0.40  # ink-to-ink space between digits
MARK_BOX_H = 0.65  # box height (outside of the line): the digits stick out 0.175 above and below
MARK_SIDE = 0.22  # ink to outside of the box line, left and right
MARK_STROKE = 0.7  # box line, mm (0.054 x cap): wide enough to print
MARK_GAP = 0.6  # line stops this far from each digit's convex hull, mm (0.046 x cap)


def mark_cs():
    """The 313 mark: three spaced digits over a thin box that is too short for them.

    The box line is cut back from each digit's convex hull by MARK_GAP, so it never shows inside the
    open side of a 3; pieces shorter than about 1.5 mm are dropped. What is left are the box's two
    side edges and short pieces of its top and bottom edges in the spaces between the digits."""
    cx, cy = MARK_C
    digits = [text_cs(ch, MARK_CAP, 0, cy) for ch in "313"]
    widths = [d.bounds()[2] - d.bounds()[0] for d in digits]
    x = cx - (sum(widths) + 2 * MARK_TRACK * MARK_CAP) / 2
    placed = []
    for d, w in zip(digits, widths):
        placed.append(d.translate((x + w / 2, 0)))
        x += w + MARK_TRACK * MARK_CAP
    ink = placed[0] + placed[1] + placed[2]
    x0, _, x1, _ = ink.bounds()
    bw = x1 - x0 + 2 * MARK_SIDE * MARK_CAP
    bh = MARK_BOX_H * MARK_CAP
    frame = rrect(bw, bh, 0.0, cx, cy) - rrect(bw - 2 * MARK_STROKE, bh - 2 * MARK_STROKE, 0.0, cx, cy)
    frame = frame - off(placed[0].hull() + placed[1].hull() + placed[2].hull(), MARK_GAP)
    for piece in frame.decompose():
        if piece.area() > MARK_STROKE * 1.5:
            ink = ink + piece
    return ink


def numbers_cs():
    """Knobs numbered 1-3 from the left (box.knobs.one/.two/.three), so code can give them any job."""
    out = None
    for i, (x, y) in enumerate(sorted(B.KNOBS.values()), 1):
        t = text_cs(str(i), LABEL_CAP, x, y - KNOB_D / 2 - 3.2)
        out = t if out is None else out + t
    return out


def rings_cs():
    """A ring round every key: from the hole wall out past its 45 degree bevel by RING_EXTRA.

    Taken with the lid material (see color_parts), this colours the lid's side of the V groove round
    each cap plus a thin line on the lid top. Between pads the lid is only 0.2 mm wide at the surface,
    so neighbouring rings join into one line there."""
    w, h, r = PAD_CAP
    reach = CLEAR + CAP_CHAMFER + RING_EXTRA
    outer = [off(rrect(w, h, r, x, y), reach) for x, y in B.PADS]
    outer += [circle(FACE_CAP_D + 2 * reach, x, y) for x, y in B.FACE_KEYS.values()]
    inner = [off(rrect(w, h, r, x, y), CLEAR / 2) for x, y in B.PADS]  # well inside the gap: only the lid counts
    inner += [circle(FACE_CAP_D + CLEAR, x, y) for x, y in B.FACE_KEYS.values()]
    o, i = outer[0], inner[0]
    for a in outer[1:]:
        o = o + a
    for a in inner[1:]:
        i = i + a
    # close the outline by 0.3 mm so rings that only just touch (side keys 12 mm apart, pad corners)
    # become one shape instead of knife-edge contacts the STL can't hold
    return off(off(o, 0.3), -0.3) - i


def shoulder_marks_cs():
    """A short highlight bar on the lid's top edge over each shoulder button."""
    y_in, _ = shoulder_wall_y()
    out = None
    for x in B.SHOULDERS.values():
        bar = rrect(SHOULDER_TAB_W - 2, 0.8, 0.39, x, y_in - 0.6)
        out = bar if out is None else out + bar
    return out


def color_parts():
    """The top shell as four parts by colour, box frame. Their union is the whole shell."""
    body = shell_body() - shell_cuts()
    band = box(30, 200, -180, -30, LID_TOP - COLOR_DEPTH, LID_TOP + 1)
    # one cutter for both sides: the shell is the body minus it and the highlight is the body inside it
    # (subtracting the highlight itself again leaves knife-edge contacts at the pad corners)
    cutter = prism(rings_cs() + numbers_cs() + shoulder_marks_cs() + mark_cs(), LID_TOP - COLOR_DEPTH, LID_TOP + 1)
    highlight = cutter ^ body
    pad_caps = [pad_cap(x, y) for x, y in B.PADS]
    key_caps = [face_cap(x, y) for x, y in B.FACE_KEYS.values()]
    lower = [c - band for c in pad_caps + key_caps]
    return {
        "shell": union([body - cutter] + lower),
        "pads": union([c ^ band for c in pad_caps]),
        "keys": union([c ^ band for c in key_caps]),
        "highlight": highlight,
    }


def one_color_shell():
    """The same shell for a printer without an AMS: knob numbers and the 313 mark engraved; the grooves stay plain."""
    body = shell_body() - shell_cuts() - prism(numbers_cs() + mark_cs(), LID_TOP - ENGRAVE, LID_TOP + 1)
    return union([body] + caps())


# ---- export ---------------------------------------------------------------------------------
def to_trimesh(m):
    mesh = m.to_mesh()
    tris = np.asarray(mesh.tri_verts, dtype=np.int64)
    # manifold splits a vertex where faces from different inputs meet; the merge vectors join them again
    remap = np.arange(len(mesh.vert_properties))
    remap[np.asarray(mesh.merge_from_vert, dtype=np.int64)] = np.asarray(mesh.merge_to_vert, dtype=np.int64)
    return trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], remap[tris], process=False)


def for_print(t, flip, bed=128.0):
    """Flip (lid top onto the plate) if asked, centre on the A1 bed, sit on z = 0."""
    t = t.copy()
    if flip:
        t.apply_transform(trimesh.transformations.rotation_matrix(math.pi, (1, 0, 0)))
    lo, hi = t.bounds
    t.apply_translation((bed - (lo[0] + hi[0]) / 2, bed - (lo[1] + hi[1]) / 2, -lo[2]))
    return t


def for_print_set(meshes, flip, bed=128.0):
    """for_print for several parts that must keep their places relative to each other."""
    whole = for_print(trimesh.util.concatenate(list(meshes)), flip, bed)
    t = trimesh.util.concatenate(list(meshes))
    if flip:
        t.apply_transform(trimesh.transformations.rotation_matrix(math.pi, (1, 0, 0)))
    shift = whole.bounds[0] - t.bounds[0]
    out = []
    for m in meshes:
        m = m.copy()
        if flip:
            m.apply_transform(trimesh.transformations.rotation_matrix(math.pi, (1, 0, 0)))
        m.apply_translation(shift)
        out.append(m)
    return out


def save(t, path):
    t.export(path)
    back = trimesh.load(path, force="mesh")  # what the slicer and make_a1_project.py will see
    bodies = len(back.split(only_watertight=False))
    print(f"{path.name}: {back.extents.round(1).tolist()} mm, watertight={back.is_watertight}, bodies={bodies}")
    if not back.is_watertight:
        raise SystemExit(f"{path.name} is not watertight after the STL round trip")


def main():
    global _ADD, CLEAR
    from manifold3d import OpType

    _ADD = OpType.Add
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clear", type=float, default=CLEAR, help="print-in-place gap per side, mm")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()
    CLEAR = args.clear
    args.out.mkdir(parents=True, exist_ok=True)

    color_dir = args.out / "color"
    color_dir.mkdir(exist_ok=True)
    parts = color_parts()
    names = list(parts)
    box_frame = [to_trimesh(parts[n]) for n in names]
    for n, t in zip(names, for_print_set(box_frame, flip=True)):
        save(t, color_dir / f"313box_p5_top_shell_{n}.stl")
    # the screen rest rides along on the same plate, lying on its side in the shell's black (no extra swaps),
    # long side along y, to the right of the shell
    rest = screen_rest()
    bb = rest.bounding_box()
    rest = rest.translate((-(bb[0] + bb[3]) / 2, -(bb[1] + bb[4]) / 2, -bb[2])).rotate((90, 0, 0)).rotate((0, 0, 90))
    bb = rest.bounding_box()
    save(to_trimesh(rest.translate((209.0 - (bb[0] + bb[3]) / 2, 128.0 - (bb[1] + bb[4]) / 2, -bb[2]))),
         color_dir / "313box_p5_top_shell_screen_rest.stl")
    # the whole shell the right way up, for renders and checks; not for printing (parts touch, so not one solid)
    trimesh.util.concatenate(box_frame).export(args.out / "313box_p5_top_shell_box_frame.stl")
    for n, t in zip(names, box_frame):
        t.export(color_dir / f"box_frame_{n}.stl")  # renders and the 3D viewer, not for printing
    save(for_print(to_trimesh(one_color_shell()), flip=True), args.out / "313box_p5_top_shell.stl")

    body = shell_body() - shell_cuts()
    # fit coupon: the middle of the lid (DECAY knob hole, screen window and cradle, 2 face keys, first pad
    # row). Hold it over the box to check the window lines up with the pixels and the caps move freely.
    x0, x1, y0, y1 = 76.0, 137.0, -110.0, -51.0
    region = box(x0, x1, y0, y1, -2, LID_TOP + 2)
    coupon = union([body ^ region] + caps(lambda x, y: x0 + 6 < x < x1 - 6 and y0 + 4 < y < y1))
    # and the SHIFT corner (its flexure tab), moved 4 mm left so the two pieces stand apart
    sx = B.SHOULDERS["SHIFT"]
    shift = (body ^ box(sx - 8, sx + 8, -60, -46, -2, LID_TOP + 2)).translate((-4, 0, 0))
    coupon = union([coupon, shift])
    save(for_print(to_trimesh(coupon), flip=True), args.out / "313box_p5_top_fit_coupon.stl")

    # small parts: knob caps (3 + a spare), the shaft gauge, and the screen rest lying on its side
    kb, kp = knob_parts()
    spots = [(-30 + i * 20, 12, 0) for i in range(4)]
    rest = screen_rest()
    (rx0, ry0, rz0), (rx1, ry1, _) = rest.bounding_box()[:3], rest.bounding_box()[3:]
    rest = rest.translate((-(rx0 + rx1) / 2, -(ry0 + ry1) / 2, -rz0)).rotate((90, 0, 0))
    lo = rest.bounding_box()
    plate = {
        "knobs": union([kb.translate(p) for p in spots]),
        "pointers": union([kp.translate(p) for p in spots]),
        "gauge_rest": union([shaft_gauge().translate((0, -12, 0)), rest.translate((0, -27 - (lo[1] + lo[4]) / 2, -lo[2]))]),
    }
    # batch plates: two tops per plate (one 56 mm up, one 56 mm down; screen rests beside each), 12 knobs
    names2 = names + ["screen_rest"]
    singles = [trimesh.load(color_dir / f"313box_p5_top_shell_{n}.stl") for n in names2]
    for n, t in zip(names2, singles):
        pair = [t.copy(), t.copy()]
        pair[0].apply_translation((0, 56.0, 0))
        pair[1].apply_translation((0, -56.0, 0))
        save(trimesh.util.concatenate(pair), color_dir / f"313box_p5_top_shell_x2_{n}.stl")
    twelve = [(-20 + (i % 3) * 20, -30 + (i // 3) * 20, 0) for i in range(12)]
    k12 = [to_trimesh(union([kb.translate(p) for p in twelve])), to_trimesh(union([kp.translate(p) for p in twelve]))]
    for n, t in zip(("knobs", "pointers"), for_print_set(k12, flip=False)):
        save(t, color_dir / f"313box_p5_knobs12_{n}.stl")
    # just the three knobs, for a quick print
    three = [(-20 + i * 20, 0, 0) for i in range(3)]
    knobs3 = [to_trimesh(union([kb.translate(p) for p in three])), to_trimesh(union([kp.translate(p) for p in three]))]
    for n, t in zip(("knobs", "pointers"), for_print_set(knobs3, flip=False)):
        save(t, color_dir / f"313box_p5_knobs3_{n}.stl")
    small = [to_trimesh(m) for m in plate.values()]
    for n, t in zip(plate, for_print_set(small, flip=False)):
        save(t, color_dir / f"313box_p5_small_parts_{n}.stl")
    save(for_print(trimesh.util.concatenate([to_trimesh(knob_single().translate(p)) for p in spots] + small[2:]), flip=False),
         args.out / "313box_p5_knob_caps.stl")
    k = knob_single()
    save(to_trimesh(k), args.out / "313box_p5_knob_cap_single.stl")
    # 30 one-colour knobs centred on a 150 mm bed (FlashForge / FlashPrint); print it twice for 60
    thirty = [(-50 + (i % 6) * 20, -40 + (i // 6) * 20, 0) for i in range(30)]
    save(for_print(to_trimesh(union([k.translate(p) for p in thirty])), flip=False, bed=75.0),
         args.out / "313box_p5_knobs_x30_flashforge.stl")
    save(for_print(to_trimesh(raised_caps()), flip=False), args.out / "313box_p5_raised_caps.stl")


if __name__ == "__main__":
    main()
