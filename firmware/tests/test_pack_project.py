"""pack_project.py writes the same project file that 313 Studio's Export does.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tools"))

import pack_project  # noqa: E402


def example(name):
    with open(os.path.join(ROOT, "examples", name)) as f:
        return f.read()


class PackProjectTest(unittest.TestCase):
    def test_the_file_studio_imports(self):
        project, code = example("melodic_synth_project.json"), example("melodic_synth.py")
        packed = json.loads(pack_project.pack(project, code))
        self.assertEqual((packed["kind"], packed["version"]), ("313-studio-project", 1))
        self.assertEqual(packed["project"], json.loads(project))
        self.assertEqual(packed["code"], code)
        self.assertEqual((packed["aiLog"], packed["clips"]), ([], {}))

    def test_the_key_line_follows_the_project(self):
        project = json.loads(example("melodic_synth_project.json"))
        project["music"] = {"key": "C", "scale": "major_pent"}
        code = 'import box\nKEY = "A minor pentatonic"   # try another\nbox.music.key = KEY\n'
        packed = json.loads(pack_project.pack(json.dumps(project), code))
        self.assertEqual(packed["code"], code.replace("A minor", "C major"))

    def test_a_project_with_no_key_leaves_the_line_alone(self):
        code = 'KEY = "A minor pentatonic"\n'
        self.assertEqual(pack_project.code_in_key(code, {"sounds": {}}), code)

    def test_a_project_the_box_would_repair_is_not_packed(self):
        project = json.loads(example("melodic_synth_project.json"))
        project["beat"]["tempo"] = "fast"
        with self.assertRaises(ValueError):
            pack_project.pack(json.dumps(project), "")

    def test_a_project_with_recordings_is_not_packed(self):
        project = json.loads(example("melodic_synth_project.json"))
        project["sounds"]["voice"] = {"wave": "clip", "clip": "voice.wav", "volume": 0.5}
        with self.assertRaisesRegex(ValueError, "voice"):
            pack_project.pack(json.dumps(project), "")


if __name__ == "__main__":
    unittest.main()
