#!/usr/bin/env python3
"""Build the plain-back bottom shell with the standard lid lip and speaker mount."""

from pathlib import Path
from tempfile import TemporaryDirectory

import trimesh

from add_back_logo import plain_back
from make_shoulders_under_shell import build

ENCLOSURE = Path(__file__).resolve().parents[1]
DEEP_SHELL = ENCLOSURE / "p5-shell" / "313box_p5_shell_deep35.stl"
PLAIN_BOTTOM = ENCLOSURE / "bottom-lip" / "313box_p5_shell_deep35_plain_lip.stl"


def build_plain_bottom():
    shell = plain_back(DEEP_SHELL, no_batteries=True, no_sensor_posts=True)
    return build(shell, with_tabs=False)


def main():
    with TemporaryDirectory(dir=PLAIN_BOTTOM.parent) as staging:
        stl = Path(staging) / PLAIN_BOTTOM.name
        build_plain_bottom().export(stl)
        mesh = trimesh.load_mesh(stl)
        if not mesh.is_volume:
            raise SystemExit("Plain bottom shell needs a watertight mesh with consistent winding")
        stl.replace(PLAIN_BOTTOM)
    print(f"{PLAIN_BOTTOM.name}: {mesh.extents.round(1).tolist()} mm")


if __name__ == "__main__":
    main()
