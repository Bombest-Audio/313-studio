"""firmware/tools/box_check.py runs a list of checks on a real box (tools/box_check_steps.py is the list). The same
list must pass on the pretend box, so the checker itself is checked before anyone trusts it on hardware.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from sim.simbox import SimBox  # noqa: E402
import box_check_steps  # noqa: E402


class BoxCheckOnThePretendBox(unittest.TestCase):
    def setUp(self):
        self.box = SimBox()
        self.addCleanup(self.box.close)
        self.box.run(1.7)

    def go(self, ms, each=None):
        """Run the pretend box for ms of its own time, calling each() after every pass."""
        for _ in range(int(ms // 10)):
            self.box.run(0.01)
            if each:
                each()

    def test_every_check_passes(self):
        results = box_check_steps.run(self.box.engine, self.go)
        failed = [r for r in results if not r[0]]
        self.assertEqual(failed, [])
        self.assertGreaterEqual(len(results), 20)

    def test_a_check_that_is_wrong_is_reported_as_failed(self):
        """A checker that can't fail proves nothing: break the roll and its checks must say so."""
        self.box.engine.roll.due = lambda when, already: []
        results = box_check_steps.run(self.box.engine, self.go)
        failed = [name for ok, name, got, want in results if not ok]
        self.assertTrue(any("roll" in name for name in failed), failed)


if __name__ == "__main__":
    unittest.main()
