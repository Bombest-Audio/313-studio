"""Build the single-case FlashPrint STL plates from the enclosure sources."""

import argparse
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import trimesh

from add_back_logo import plain_back
from make_shoulders_under_shell import build as build_bottom
from make_top_shell import for_print

ENCLOSURE = Path(__file__).resolve().parents[1]
BATCH = ENCLOSURE / "batch"
LAYOUT_GAP = 5.0  # mm between the shell and the small part behind it
BED_SIZE = 150.0


def plate(shell, accessory):
    shell = for_print(shell, flip=False, bed=0)
    accessory = accessory.copy()
    accessory.apply_transform(trimesh.transformations.rotation_matrix(pi / 2, (0, 0, 1)))
    accessory = for_print(accessory, flip=False, bed=0)
    accessory.apply_translation((0, shell.bounds[1, 1] + LAYOUT_GAP - accessory.bounds[0, 1], 0))
    result = for_print(trimesh.util.concatenate([shell, accessory]), flip=False, bed=0)
    if max(result.extents[:2]) > BED_SIZE:
        raise ValueError(f"Plate exceeds the {BED_SIZE:g} mm bed: {result.extents[:2]}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=BATCH, help="folder for the STLs and ZIP")
    args = parser.parse_args()

    top = ENCLOSURE / "top-shell"
    bottom = plain_back(
        ENCLOSURE / "p5-shell" / "313box_p5_shell_deep35.stl",
        no_batteries=True,
        no_sensor_posts=True,
    )
    plates = {
        "1_top_plate_x1.stl": plate(
            trimesh.load_mesh(top / "313box_p5_top_shell.stl"),
            trimesh.load_mesh(top / "color" / "313box_p5_top_shell_screen_rest.stl"),
        ),
        "2_bottom_plate_x1.stl": plate(
            build_bottom(bottom, with_tabs=False),
            trimesh.load_mesh(ENCLOSURE / "bottom-lip" / "313box_p5_shell_deep35_logo_lip_speaker_bar.stl"),
        ),
    }

    args.out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.out) as staging:
        staged = Path(staging)
        for name, mesh in plates.items():
            mesh.export(staged / name)
            if not trimesh.load_mesh(staged / name).is_volume:
                raise ValueError(f"{name} needs a watertight mesh with consistent winding")
        readme = "READ-ME.txt"
        (staged / readme).write_bytes((BATCH / "flashforge" / readme).read_bytes())
        archive = staged / "313box_flashforge_stl.zip"
        with ZipFile(archive, "w") as bundle:
            for name in (*plates, readme):
                entry = ZipInfo(f"flashforge/{name}")
                entry.external_attr = 0o644 << 16
                bundle.writestr(entry, (staged / name).read_bytes(), compress_type=ZIP_DEFLATED)

        destination = args.out / "flashforge"
        destination.mkdir(exist_ok=True)
        for name in (*plates, readme):
            (staged / name).replace(destination / name)
        archive.replace(args.out / archive.name)


if __name__ == "__main__":
    main()
