"""The first hit of a sound must play at once. On the box, loading the sound module builds five wave tables and
takes about half a second (measured Nov 17), so it has to happen during the boot, never on a pad press.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402


class Unloadable:
    """Stands in for box.sound after the boot. Importing a name from it fails, the way a slow load would stall."""


class FirstHit(BoxCase):
    def setUp(self):
        super().setUp()
        self.real = sys.modules.get("box.sound")
        sys.modules["box.sound"] = Unloadable()
        self.addCleanup(self.put_back)

    def put_back(self):
        if self.real is None:
            del sys.modules["box.sound"]
        else:
            sys.modules["box.sound"] = self.real

    def test_the_boot_loads_the_sound_module(self):
        self.assertIsNotNone(self.real)

    def test_a_pad_press_after_the_boot_loads_nothing(self):
        self.pad(0)
        self.assertEqual(len(self.hw.played), 1)

    def test_the_first_step_of_the_beat_loads_nothing(self):
        self.key("PLAY")
        self.box.run(0.3)
        self.assertGreater(len(self.hw.played), 0)


if __name__ == "__main__":
    unittest.main()
