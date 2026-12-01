#!/usr/bin/env python3
"""The bottom shell with a lip and a plain back: no logo, no company name (D-Hack boxes carry none).

Takes the deep shell with the back logo and its inlay, joins them so the back is flat and solid, then adds the same lip
as make_shoulders_under_shell.py. Writes bottom-lip/313box_p5_shell_deep35_plain_lip.stl, one black part. The speaker bar
is the same as bottom-lip/..._logo_lip_speaker_bar.stl.

Usage (from hardware/enclosure): python3 tools/make_plain_bottom.py
"""
import sys
from pathlib import Path

import trimesh

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_shoulders_under_shell as M  # noqa: E402

ENCLOSURE = HERE.parent


def main():
    shell = trimesh.load(ENCLOSURE / "p5-shell" / "313box_p5_shell_deep35_logo.stl", force="mesh")
    inlay = trimesh.load(ENCLOSURE / "p5-shell" / "313box_p5_shell_deep35_logo_inlay.stl", force="mesh")
    blank = trimesh.boolean.union([shell, inlay], engine="manifold")
    if not blank.is_watertight:
        sys.exit("shell plus inlay is not watertight")
    out = M.build(blank, with_tabs=False)
    if not out.is_watertight:
        sys.exit("plain bottom shell is not watertight")
    path = ENCLOSURE / "bottom-lip" / "313box_p5_shell_deep35_plain_lip.stl"
    out.export(path)
    print(f"{path.name}: {out.extents.round(1).tolist()} mm")


if __name__ == "__main__":
    main()
