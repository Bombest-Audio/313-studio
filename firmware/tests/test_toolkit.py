"""The "Start from nothing" toolkit: a project and a my_box.py that show each part on the screen as it is used.
Both live in firmware/examples/ and the app imports them. Run: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402
from sim.simbox import SimBox  # noqa: E402
from box import project as projectmod  # noqa: E402

EXAMPLES = os.path.join(ROOT, "examples")


def read(name):
    with open(os.path.join(EXAMPLES, name)) as f:
        return f.read()


class ToolkitProjectTest(unittest.TestCase):
    def test_loads_without_errors(self):
        p, errors = projectmod.load(read("toolkit_project.json"))
        self.assertEqual(errors, [])
        self.assertEqual(p["personality"], "toolkit")
        self.assertEqual(p["screen"]["boot_text"], "")
        self.assertEqual(p["pads"], ["n%d" % (i + 1) for i in range(16)])
        self.assertEqual(p["sounds"]["n1"]["pitch"], 262)
        self.assertTrue(all("x" not in steps for steps in p["beat"]["patterns"][0].values()))
        self.assertEqual(p["moves"]["shake"], "none")
        self.assertEqual(p["hand"]["swipe_up"], "none")
        self.assertEqual(p["fx"]["echo"]["mix"], 0)

    def test_pads_climb_a_major_scale(self):
        p = json.loads(read("toolkit_project.json"))
        pitches = [p["sounds"]["n%d" % (i + 1)]["pitch"] for i in range(16)]
        self.assertEqual(pitches, sorted(pitches))
        self.assertAlmostEqual(pitches[7] / pitches[0], 2, delta=0.02)     # pad 8 is an octave above pad 1


class ToolkitOnBoxTest(unittest.TestCase):
    def setUp(self):
        self.box = SimBox(project_text=read("toolkit_project.json"), my_box_text=read("toolkit.py"))
        self.addCleanup(self.box.close)
        self.box.run(1.7)

    def shown(self):
        now = self.box.now_ms()
        cur = self.box.engine.toasts.current(now)
        return cur[0] if cur else ""

    def test_a_pad_shows_its_number(self):
        self.box.hw.press_pad(0)
        self.box.run(0.05)
        self.box.hw.release_pad(0)
        self.box.run(0.05)
        self.assertEqual(self.shown(), "PAD 1")
        self.box.hw.press_pad(15)
        self.box.run(0.05)
        self.assertEqual(self.shown(), "PAD 16")

    def test_a_knob_shows_its_value(self):
        self.box.hw.turn_knob(0, 0.9)
        self.box.run(0.3)
        self.assertEqual(self.shown(), "TONE 90")

    def test_tilt_and_hand_show_their_values(self):
        self.box.hw.tilt_to(-0.3, 0)
        self.box.run(0.3)
        self.assertEqual(self.shown(), "TILT -0.3")
        self.box.hw.hand_at(0.7)
        self.box.run(0.3)
        self.assertEqual(self.shown(), "HAND 0.7")

    def test_nothing_shows_at_start_until_something_moves(self):
        fresh = SimBox(project_text=read("toolkit_project.json"), my_box_text=read("toolkit.py"))
        self.addCleanup(fresh.close)
        for _ in range(6):                               # the first second and a half, a tick at a time
            fresh.run(0.25)
            cur = fresh.engine.toasts.current(fresh.now_ms())
            self.assertIsNone(cur, "showed %r with nothing touched" % (cur,))

    def test_no_hook_errors(self):
        self.box.run(2)
        from box import hooks
        self.assertEqual(hooks.errors, [])


if __name__ == "__main__":
    unittest.main()
