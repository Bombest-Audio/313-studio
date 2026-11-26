#!/usr/bin/env python3
"""Build the Bambu A1 projects for the top shell, the fit coupon and the knob caps.

Runs make_a1_project.py on each STL from make_top_shell.py (same A1 settings as the stock
shell project), then changes the few settings these parts need, and slices with the Bambu Studio CLI:
  - brim off: the key caps start on the plate inside their holes, and a brim would weld them to the lid;
  - PETG Basic in the slot on Textured PEI with a 30 mm/s first layer (the stock project is PLA on the Cool Plate);
  - everything else as the stock project.

The template is the stock shell project, p5-shell/313box_p5_shell_A1_project.3mf. If p5-shell/ is not
next to tools/, pass --template.

Usage (from hardware/enclosure):
  python3 tools/make_top_shell.py
  python3 tools/make_top_shell_projects.py --slice
"""
import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import make_a1_project as A1
from make_color_projects import apply_filament, filament_preset

HERE = Path(__file__).resolve().parent
TOP = HERE.parent / "top-shell"
PARTS = ["313box_p5_top_shell.stl", "313box_p5_top_fit_coupon.stl", "313box_p5_knob_caps.stl", "313box_p5_key_toppers.stl"]
SETTINGS = {"brim_type": "no_brim", "curr_bed_type": "Textured PEI Plate", "initial_layer_speed": ["30"]}
FILAMENT = "Bambu PETG Basic @BBL A1"  # the stock project is PLA; these parts are PETG


def patch(project, settings):
    tmp = project.with_suffix(".tmp")
    with zipfile.ZipFile(project) as src, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            data = src.read(info.filename)
            if info.filename == "Metadata/project_settings.config":
                cfg = json.loads(data)
                cfg.update(settings)
                apply_filament(cfg, 1, filament_preset(FILAMENT))
                cfg["filament_colour"][0] = "#1B1B1B"
                data = json.dumps(cfg, indent=4).encode()
            dst.writestr(info, data)
    tmp.replace(project)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--template", type=Path, default=A1.TEMPLATE)
    ap.add_argument("--slice", action="store_true")
    args = ap.parse_args()
    if not args.template.exists():
        sys.exit(f"template {args.template} not found; pass --template path/to/313box_p5_shell_A1_project.3mf")
    A1.TEMPLATE = args.template

    for name in PARTS:
        stl = TOP / name
        out = stl.with_name(stl.stem + "_A1_project.3mf")
        sys.argv = ["make_a1_project.py", str(stl), "--out", str(out)]
        A1.main()
        patch(out, SETTINGS)
        if args.slice:
            sliced = out.with_name(out.stem + ".sliced.3mf")
            cmd = [str(A1.BAMBU), "--slice", "0", "--export-3mf", str(sliced.resolve()), str(out.resolve())]
            result = subprocess.run(cmd, capture_output=True, text=True)
            if result.returncode != 0 or not sliced.exists():
                print(result.stdout[-2000:], result.stderr[-2000:], sep="\n")
                sys.exit(f"Bambu Studio CLI failed on {out.name} (exit {result.returncode}); slice it by hand")
            sliced.replace(out)
            print(f"sliced {out.name}")


if __name__ == "__main__":
    main()
