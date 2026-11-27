"""Stage the box package's Python sources for the CircuitPython manifest."""
from pathlib import Path
from shutil import copyfile
import sys


def stage_box(source: Path, stage: Path) -> None:
    initializer = source / "__init__.py"
    if not initializer.is_file() or initializer.is_symlink():
        raise ValueError(f"missing box package: {source}")
    package = stage / "lib" / "box"
    for module in sorted(source.rglob("*.py")):
        if not module.is_file() or module.is_symlink():
            continue
        target = package / module.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        copyfile(module, target)
    # opt=3 leaves line numbers out of the frozen bytecode, about 8 KB of flash. Team code keeps its line numbers
    # (it is compiled on the box); for engine tracebacks with lines, run the plain build that loads /lib/box.
    (stage / "manifest.py").write_text('freeze("lib", opt=3)\n', encoding="utf-8")


if __name__ == "__main__":
    stage_box(Path(sys.argv[1]), Path(sys.argv[2]))
