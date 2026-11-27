"""A base class for tests that run the real engine on the pretend box. Not a test file itself."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from sim.simbox import SimBox  # noqa: E402


def knob_test_project():
    """The starter project with a kick whose numbers the knob tests count on: decay 350 ms (about 0.22 of the DECAY
    knob, well away from where the knobs rest at boot), pitch 55 Hz, volume 0.9. Tests about knobs use this, so a
    new starter kit can change its kick without moving them."""
    import json
    with open(os.path.join(ROOT, "CIRCUITPY", "project.json")) as f:
        p = json.load(f)
    p["sounds"]["kick"] = {"wave": "sine", "pitch": 55, "drop": {"octaves": 2, "ms": 62}, "decay_ms": 350, "volume": 0.9}
    return json.dumps(p)


class BoxCase(unittest.TestCase):
    MY_BOX = None                 # team code to put on the pretend disk (None = the starter my_box.py)
    PROJECT = None                # project.json text for the pretend disk (None = the starter)

    def setUp(self):
        self.box = SimBox(project_text=self.PROJECT, my_box_text=self.MY_BOX)
        self.addCleanup(self.box.close)
        self.hw = self.box.hw
        self.engine = self.box.engine
        self.c = self.engine.controls
        self.box.run(1.7)                 # past the boot text, so the screen shows the selected sound

    def key(self, name, hold=0.03):
        """Tap a key: down, up."""
        self.hw.press_key(name)
        self.box.run(hold)
        self.hw.release_key(name)
        self.box.run(0.03)

    def down(self, name):
        self.hw.press_key(name)
        self.box.run(0.03)

    def up(self, name):
        self.hw.release_key(name)
        self.box.run(0.03)

    def pad(self, n, hold=0.03):
        self.hw.press_pad(n)
        self.box.run(hold)
        self.hw.release_pad(n)
        self.box.run(0.03)

    def turn(self, i, v):
        self.hw.turn_knob(i, v)
        self.box.run(0.05)

    def lock(self, on=True):
        self.box.send(**{"set": "demo_lock", "v": on})
        self.box.run(0.05)

    def big(self):
        self.box.run(0.11)
        return self.box.display.snapshot()["big"]
