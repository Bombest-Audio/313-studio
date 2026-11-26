#!/usr/bin/env python3
"""Render the top shell for review: Blender pictures of the box, and cut-through drawings.

Writes top-shell/renders/ (JPEG pictures, sections.png). Needs Blender on the PATH and the STLs from make_top_shell.py.
The board, switches, pots and OLED in the pictures are plain blocks from p5_board.py sizes,
there only to show fit; the bottom shell is the printed p5-shell STL.

Usage (from hardware/enclosure):
  python3 tools/render_top_shell.py [--bottom p5-shell/313box_p5_shell_deep35_logo.stl]
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import trimesh  # noqa: E402
from manifold3d import OpType  # noqa: E402

import make_top_shell as T  # noqa: E402
import p5_board as B  # noqa: E402

HERE = Path(__file__).resolve().parent
TOP = HERE.parent / "top-shell"
RENDERS = TOP / "renders"
SHELL_OFFSET = (-13.0, -231.0)  # p5-shell STL coordinates to board coordinates


def context_parts():
    """Plain stand-ins for what sits on the board, in the box frame."""
    box, cyl = T.box, T.cyl
    parts = {"board": T.prism(T.poly(B.OUTLINE) - T.rrect(12, 7, 0.1, 165, -63.5), -1.6, 0)}
    sw = [box(x - 3, x + 3, y - 3, y + 3, 0, 3.5) for x, y in B.PADS + list(B.FACE_KEYS.values())]
    parts["switches"] = T.union(sw)
    parts["plungers"] = T.union([cyl(3.5, 3.5, B.SWITCH_TOP, x, y) for x, y in B.PADS + list(B.FACE_KEYS.values())])
    parts["pots"] = T.union([box(x - 4.85, x + 4.85, y - 5.5, y + 6.5, 0, B.POT_BODY_TOP) for x, y in B.KNOBS.values()])
    parts["shafts"] = T.union([T.prism(T.d_cut(B.SHAFT_D, B.SHAFT_FLAT).translate((x, y)), B.POT_BODY_TOP, 20.0) for x, y in B.KNOBS.values()])
    (mx, my), (ax, ay) = T.oled_frame()
    top = my + B.OLED_PCB[1] / 2
    parts["oled_pcb"] = T.union([box(mx - 17.7, mx + 17.7, my - 16.75, my + 16.75, B.OLED_PCB_BOTTOM, B.OLED_PCB_BOTTOM + 1.6),
                                 box(109.9, 120.1, -56.75, -54.25, 0, B.OLED_PCB_BOTTOM)])
    parts["oled_glass"] = box(mx - 17.25, mx + 17.25, top - 27.5, top - 4.5, B.OLED_PCB_BOTTOM + 1.6, B.OLED_PCB_BOTTOM + 3.0)
    parts["oled_pixels"] = box(ax - 14.71, ax + 14.71, ay - 7.35, ay + 7.35, B.OLED_PCB_BOTTOM + 3.0, B.OLED_PCB_BOTTOM + 3.15)
    w, yb, yf, h = B.SHOULDER_BODY
    d, zc, tip = B.SHOULDER_BUTTON
    sh = []
    for x in B.SHOULDERS.values():
        sh.append(box(x - w / 2, x + w / 2, yb, yf, 0, h))
        sh.append(T.Manifold.cylinder(tip - yf + 0.01, d / 2, d / 2, 48).rotate((-90, 0, 0)).translate((x, yf - 0.01, zc)))
    parts["shoulders"] = T.union(sh)
    parts["rest"] = T.screen_rest()
    # the raised caps (fitted in place of the print-in-place ones): only their part above the face shows
    zt = T.LID_TOP + T.KEY_RAISE
    raised = [T.pad_cap(x, y, zt) for x, y in B.PADS] + [T.face_cap(x, y, zt) for x, y in B.FACE_KEYS.values()]
    parts["toppers"] = T.union(raised) ^ T.box(40, 190, -170, -40, T.LID_TOP, zt + 1)
    kb, kp = T.knob_parts()
    parts["knobs"] = T.union([kb.translate((x, y, T.KNOB_SEAT)) for x, y in B.KNOBS.values()])
    parts["pointers"] = T.union([kp.translate((x, y, T.KNOB_SEAT)) for x, y in B.KNOBS.values()])
    return parts


BPY = r'''
import bpy, math, sys, json
from mathutils import Vector
args = json.loads(sys.argv[sys.argv.index("--") + 1])
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.display.shading.light = "STUDIO"
scene.display.shading.color_type = "OBJECT"
scene.display.shading.show_cavity = True
scene.display.shading.cavity_type = "BOTH"
scene.display.shading.show_shadows = True
scene.display.shading.shadow_intensity = 0.35
scene.render.resolution_x, scene.render.resolution_y = 1600, 1100
scene.render.film_transparent = False
scene.world = bpy.data.worlds.new("w")
scene.display.shading.background_type = "VIEWPORT"
scene.display.shading.background_color = (0.95, 0.94, 0.91)
objs = {}
for name, (path, color, offset) in args["parts"].items():
    bpy.ops.wm.stl_import(filepath=path)
    o = bpy.context.selected_objects[0]
    o.name = name
    o.color = (*color, 1.0)
    o.location = offset
    objs[name] = o
cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
centre = Vector((115.0, -103.0, 0.0))
for shot in args["shots"]:
    for name, o in objs.items():
        o.hide_render = name not in shot["show"]
        o.location = Vector(args["parts"][name][2]) + Vector(shot.get("lift", {}).get(name, (0, 0, 0)))
    d = Vector(shot["dir"]).normalized()
    cam.location = centre + Vector(shot.get("target", (0, 0, 0))) + d * shot["dist"]
    look = centre + Vector(shot.get("target", (0, 0, 0)))
    cam.rotation_euler = (look - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.lens = shot.get("lens", 60)
    cam_data.clip_start = 20
    cam_data.clip_end = 2000
    scene.render.filepath = shot["out"]
    bpy.ops.render.render(write_still=True)
'''

COLORS = {
    "bottom": (0.10, 0.10, 0.11), "top": (0.16, 0.17, 0.19), "board": (0.55, 0.10, 0.10),
    "switches": (0.05, 0.05, 0.05), "shoulders": (0.45, 0.47, 0.5), "plungers": (0.05, 0.05, 0.05), "pots": (0.15, 0.30, 0.65),
    "shafts": (0.75, 0.75, 0.72), "oled_pcb": (0.10, 0.25, 0.60), "oled_glass": (0.02, 0.02, 0.03),
    "oled_pixels": (0.55, 0.85, 1.0), "rest": (0.56, 0.56, 0.54), "toppers": (0.13, 0.13, 0.13),
    # the print colours (make_top_shell.COLORS), as render colours
    "shell": (0.11, 0.11, 0.11), "pads": (0.11, 0.11, 0.11), "keys": (0.11, 0.11, 0.11), "highlight": (0.56, 0.56, 0.54),
    "knobs": (0.56, 0.56, 0.54), "pointers": (0.08, 0.08, 0.08),
}


def blender_renders(bottom_stl, tmp):
    parts = {}
    for name, m in context_parts().items():
        p = tmp / f"{name}.stl"
        T.to_trimesh(m).export(p)
        parts[name] = [str(p), COLORS[name], (0, 0, 0)]
    top = ["shell", "pads", "keys", "highlight"]
    for n in top:
        parts[n] = [str(TOP / "color" / f"box_frame_{n}.stl"), COLORS[n], (0, 0, 0)]
    shell = trimesh.load(bottom_stl)
    shell.apply_translation((*SHELL_OFFSET, -shell.bounds[1][2]))  # rim (board top) at z = 0
    shell.export(tmp / "bottom.stl")
    parts["bottom"] = [str(tmp / "bottom.stl"), COLORS["bottom"], (0, 0, 0)]
    everything = list(parts)
    inside = [p for p in everything if p not in top + ["knobs", "pointers", "toppers"]]
    shots = [
        {"out": str(RENDERS / "assembled.png"), "show": everything, "dir": (-0.55, -1.0, 0.95), "dist": 330},
        {"out": str(RENDERS / "top_view.png"), "show": everything, "dir": (0, -0.001, 1), "dist": 300, "lens": 55},
        {"out": str(RENDERS / "exploded.png"), "show": everything, "dir": (-0.6, -1.0, 0.75), "dist": 420, "target": (0, 0, 20),
         "lift": {**{n: (0, 0, 32) for n in top + ["toppers"]}, "knobs": (0, 0, 60), "pointers": (0, 0, 60)}},
        {"out": str(RENDERS / "board_under_top.png"), "show": inside, "dir": (-0.45, -1.0, 1.0), "dist": 300},
        {"out": str(RENDERS / "underside.png"), "show": top, "dir": (0.35, -0.6, -1.0), "dist": 300},
        {"out": str(RENDERS / "shoulders.png"), "show": everything, "dir": (-0.25, 1.0, 0.45), "dist": 260, "target": (0, 47, 0)},
    ]
    script = tmp / "render.py"
    script.write_text(BPY)
    import json

    subprocess.run(["blender", "-b", "--python", str(script), "--", json.dumps({"parts": parts, "shots": shots})],
                   check=True, capture_output=True)


def section_drawings():
    """Cut-through drawings: through the pads and TEMPO/PLAY, through DECAY and the left keys, through the screen."""
    shell = trimesh.load(TOP / "313box_p5_top_shell_box_frame.stl")
    ctx = {n: T.to_trimesh(m) for n, m in context_parts().items()}
    cuts = [
        ("y", -113.0, "Through pad row 2 (y = -113) and TEMPO / PLAY", (76, 154)),
        ("x", 84.0, "Through SOUND, PATTERN, TEMPO (x = 84)", (-130, -48)),
        ("x", 115.0, "Through the screen and its rest (x = 115)", (-110, -47)),
        ("x", 83.0, "Through the DECAY knob (x = 83)", (-80, -50)),
    ]
    fig, axes = plt.subplots(len(cuts), 1, figsize=(12, 3.4 * len(cuts)))
    for ax, (axis, at, title, span) in zip(axes, cuts):
        normal = (0, 1, 0) if axis == "y" else (1, 0, 0)
        origin = (0, at, 0) if axis == "y" else (at, 0, 0)
        for name, mesh, color in [(n, m, COLORS[n]) for n, m in ctx.items()] + [("top", shell, (0.2, 0.2, 0.2))]:
            sec = mesh.section(plane_origin=origin, plane_normal=normal)
            if sec is None:
                continue
            for ent in sec.discrete:
                h = ent[:, 0] if axis == "y" else ent[:, 1]
                ax.fill(h, ent[:, 2], color=color, alpha=0.85 if name == "top" else 0.6, lw=0.3, ec="k")
        ax.set_xlim(*span)
        ax.set_ylim(-3, 30)
        ax.set_aspect("equal")
        ax.set_title(title, fontsize=10)
        ax.axhline(0, color="#999", lw=0.5)
        ax.set_ylabel("mm above board")
    fig.tight_layout()
    fig.savefig(RENDERS / "sections.png", dpi=130)


def main():
    T._ADD = OpType.Add
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bottom", type=Path, default=HERE.parent / "p5-shell" / "313box_p5_shell_deep35_logo.stl")
    args = ap.parse_args()
    RENDERS.mkdir(parents=True, exist_ok=True)
    section_drawings()
    with tempfile.TemporaryDirectory() as tmp:
        blender_renders(args.bottom, Path(tmp))
    from PIL import Image

    for png in RENDERS.glob("*.png"):
        if png.name != "sections.png":  # pictures as JPEG to keep the repo small
            Image.open(png).convert("RGB").save(png.with_suffix(".jpg"), quality=85)
            png.unlink()
    print("\n".join(str(p) for p in sorted(RENDERS.iterdir())))


if __name__ == "__main__":
    main()
