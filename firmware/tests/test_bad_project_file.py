"""A project.json with a wrong kind of value must still boot and play (docs/project-format.md).
The app imports files from other Chromebooks and a team can hand-edit one, so every value may be wrong.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402
from sim.simbox import SimBox  # noqa: E402
from box import project as projectmod  # noqa: E402

BAD = ["abc", None, [], {}, True, -5, 99999, 0.5, [1, "x"], {"a": 1}]


def paths(node, here=()):
    """Every place in a JSON value, as a tuple of keys and indexes."""
    yield here
    if isinstance(node, dict):
        for k, v in node.items():
            yield from paths(v, here + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from paths(v, here + (i,))


def with_value(project, path, value):
    out = json.loads(json.dumps(project))
    node = out
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return out


def starter():
    with open(os.path.join(ROOT, "CIRCUITPY", "project.json")) as f:
        return json.load(f)


class BadProjectFile(unittest.TestCase):
    def test_load_never_raises_and_always_gives_a_playable_project(self):
        base = starter()
        for path in paths(base):
            if not path:
                continue
            for bad in BAD:
                with self.subTest(path=path, bad=bad):
                    text = json.dumps(with_value(base, path, bad))
                    project, _errors = projectmod.load(text)
                    self.assertIsInstance(project["beat"]["current"], int)
                    self.assertTrue(project["sounds"])

    def test_the_engine_boots_and_plays_on_every_bad_file(self):
        base = starter()
        # Top level and one level down is where the loader has structure to trip on; the deeper values are
        # covered by the load test above.
        shallow = [p for p in paths(base) if 0 < len(p) <= 3]
        for path in shallow:
            for bad in ("abc", None, [], {}):
                with self.subTest(path=path, bad=bad):
                    box = SimBox(project_text=json.dumps(with_value(base, path, bad)))
                    try:
                        box.run(1.7)
                        box.hw.press_pad(0)
                        box.run(0.05)
                        box.hw.release_pad(0)
                        box.hw.press_key("PLAY")
                        box.run(0.5)
                    finally:
                        box.close()

    def test_a_bad_beat_current_boots(self):
        project = starter()
        project["beat"]["current"] = "abc"
        box = SimBox(project_text=json.dumps(project))
        try:
            box.run(1.7)
            self.assertEqual(box.engine.project["beat"]["current"], 0)
        finally:
            box.close()

    def test_a_shape_load_cannot_read_falls_back(self):
        project, errors = projectmod.load(json.dumps({"format": 1, "sounds": 5, "beat": "x", "pads": {}}))
        self.assertTrue(project["sounds"])
        self.assertTrue(errors)


if __name__ == "__main__":
    unittest.main()
