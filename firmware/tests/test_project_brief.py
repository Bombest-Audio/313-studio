"""The app keeps a "brief" (community card and pitch lines) in project.json. The box ignores it but must keep it,
and must accept the toolkit starting point (docs/project-format.md).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402
from box import project as projectmod  # noqa: E402

BRIEF = {"community": "my block", "person": "my cousin, 7", "need": "a loud toy", "picked": True,
         "pitch": {"who": "kids on my block", "problem": "no music room", "sound": "big drums"}}


class ProjectBriefTest(unittest.TestCase):
    def test_brief_and_toolkit_load_without_errors(self):
        with open(os.path.join(ROOT, "CIRCUITPY", "project.json")) as f:
            raw = json.load(f)
        raw["brief"] = BRIEF
        raw["personality"] = "toolkit"
        p, errors = projectmod.load(json.dumps(raw))
        self.assertEqual(errors, [])
        self.assertEqual(p["brief"], BRIEF)
        self.assertEqual(p["personality"], "toolkit")


if __name__ == "__main__":
    unittest.main()
