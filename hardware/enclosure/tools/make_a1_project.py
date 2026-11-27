#!/usr/bin/env python3
"""Make a Bambu A1 project 3MF for a shell STL, using the stock shell project as the template.

Keeps the template's printer, process and filament settings (Metadata/project_settings.config)
and swaps in the new mesh. Old G-code, slice info and thumbnails are dropped because they
belong to the old mesh. Re-slice in Bambu Studio, or let --slice do it with the Bambu Studio CLI.

Usage (from hardware/enclosure):
  python3 tools/make_a1_project.py p5-shell/313box_p5_shell_deep35.stl --slice
"""
import argparse
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import trimesh

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE.parent / "p5-shell" / "313box_p5_shell_A1_project.3mf"
BAMBU = Path("/Applications/BambuStudio.app/Contents/MacOS/BambuStudio")
BED_CENTER = 128.0  # the template centres the shell on the A1's 256 x 256 bed

# Files tied to the old mesh: dropped, and their references removed.
STALE = {
    "Metadata/plate_1.gcode",
    "Metadata/plate_1.gcode.md5",
    "Metadata/slice_info.config",
    "Metadata/plate_1.png",
    "Metadata/plate_1_small.png",
    "Metadata/plate_no_light_1.png",
    "Metadata/top_1.png",
    "Metadata/pick_1.png",
}


def object_model(mesh, header):
    """3D/Objects/object_1.model with the mesh centred on its own origin (Bambu's layout)."""
    half_z = mesh.bounds[1][2] / 2
    verts = mesh.vertices - [BED_CENTER, BED_CENTER, half_z]
    lines = [header, "   <mesh>", "    <vertices>"]
    lines += [f'     <vertex x="{x:.7g}" y="{y:.7g}" z="{z:.7g}"/>' for x, y, z in verts]
    lines += ["    </vertices>", "    <triangles>"]
    lines += [f'     <triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in mesh.faces]
    lines += ["    </triangles>", "   </mesh>", "  </object>", " </resources>", " <build/>", "</model>", ""]
    return "\n".join(lines), half_z


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stl", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--slice", action="store_true", help="slice with the Bambu Studio CLI so the project opens ready to print")
    args = ap.parse_args()
    out = args.out or args.stl.with_name(args.stl.stem + "_A1_project.3mf")

    mesh = trimesh.load(args.stl, force="mesh")
    if not mesh.is_watertight:
        sys.exit(f"{args.stl} is not watertight; fix it before printing")
    if mesh.bounds[0][2] != 0:
        sys.exit(f"{args.stl} must sit on z = 0")

    with zipfile.ZipFile(TEMPLATE) as src:
        old_obj = src.read("3D/Objects/object_1.model").decode()
        header = old_obj[: old_obj.index("   <mesh>")].rstrip("\n")
        obj_xml, half_z = object_model(mesh, header)

        main_xml = src.read("3D/3dmodel.model").decode()
        main_xml = re.sub(r'(transform="1 0 0 0 1 0 0 0 1 100 100 )[\d.]+(")', rf"\g<1>{half_z:g}\2", main_xml)

        settings = src.read("Metadata/model_settings.config").decode()
        settings = re.sub(r'face_count="\d+"', f'face_count="{len(mesh.faces)}"', settings)
        settings = re.sub(r'(source_offset_z" value=")[\d.]+', rf"\g<1>{half_z:g}", settings)
        settings = settings.replace('"313box_p5_shell_A1.3mf"', f'"{args.stl.name}"')
        settings = re.sub(r'\s*<metadata key="(gcode_file|thumbnail_file|thumbnail_no_light_file|top_file|pick_file)"[^>]*/>', "", settings)

        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
            for info in src.infolist():
                name = info.filename
                if name in STALE:
                    continue
                if name == "3D/Objects/object_1.model":
                    dst.writestr(name, obj_xml)
                elif name == "3D/3dmodel.model":
                    dst.writestr(name, main_xml)
                elif name == "Metadata/model_settings.config":
                    dst.writestr(name, settings)
                else:
                    dst.writestr(info, src.read(name))
    print(f"wrote {out}")

    if args.slice:
        if not BAMBU.exists():
            sys.exit(f"Bambu Studio not found at {BAMBU}; open {out.name} and slice by hand")
        sliced = out.with_name(out.stem + ".sliced.3mf")
        cmd = [str(BAMBU), "--slice", "0", "--export-3mf", str(sliced.resolve()), str(out.resolve())]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 or not sliced.exists():
            print(result.stdout[-2000:], result.stderr[-2000:], sep="\n")
            sys.exit(f"Bambu Studio CLI failed (exit {result.returncode}); {out.name} is still usable, slice it by hand")
        sliced.replace(out)
        print(f"sliced {out}")


if __name__ == "__main__":
    main()
