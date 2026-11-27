"""Check the source snapshot passed to CircuitPython's frozen-module build."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cpfork"))
from stage_frozen import stage_box  # noqa: E402


class StageFrozenTests(unittest.TestCase):
    def test_new_snapshot_contains_only_the_current_python_package(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "box"
            source.mkdir()
            (source / "__init__.py").touch()
            (source / "old.py").touch()
            (source / "stale.mpy").touch()
            (source / "cache.pyc").touch()
            stage_box(source, root / "first")
            self.assertTrue((root / "first/lib/box/old.py").exists())

            (source / "old.py").unlink()
            (source / "nested").mkdir()
            (source / "nested/new.py").write_text("VALUE = 2", encoding="utf-8")
            (source / "linked.py").symlink_to(source / "nested/new.py")
            second = root / "second"
            stage_box(source, second)

            files = {p.relative_to(second).as_posix() for p in second.rglob("*") if p.is_file()}
            self.assertEqual(files, {"manifest.py", "lib/box/__init__.py", "lib/box/nested/new.py"})
            self.assertEqual((second / "manifest.py").read_text(), 'freeze("lib", opt=3)\n')
