"""pack_project.py writes the same project file that 313 Studio's Export does.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import tempfile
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
        with open(pack_project.KIT) as f:
            voices = pack_project.kitmod.parse(f.read())["voices"]
        self.assertEqual(pack_project.projectmod.load(json.dumps(packed["project"]), voices)[0],
                         pack_project.projectmod.load(project, voices)[0])
        self.assertEqual(packed["code"], code)
        self.assertEqual((packed["aiLog"], packed["clips"]), ([], {}))

    def test_defaults_pack_in_studio_shape(self):
        base = {"sounds": {"a": {"wave": "sine"}}}
        cases = [base]
        full = json.loads(example("melodic_synth_project.json"))
        for key in ("pads", "name", "volume", "knobs", "screen", "format"):
            case = json.loads(json.dumps(full))
            case.pop(key)
            cases.append(case)
        case = json.loads(json.dumps(full))
        case["beat"].pop("chain")
        cases.append(case)
        case = json.loads(json.dumps(full))
        case["pads"] = case["pads"][:15]
        cases.append(case)
        with open(pack_project.KIT) as f:
            voices = pack_project.kitmod.parse(f.read())["voices"]
        for case in cases:
            with self.subTest(case=case):
                source = json.dumps(case)
                packed = json.loads(pack_project.pack(source, ""))["project"]
                self.assertEqual(len(packed["pads"]), 16)
                for key in ("format", "name", "volume", "knobs", "screen", "moves", "hand", "midi", "fx"):
                    self.assertIn(key, packed)
                self.assertIn("chain", packed["beat"])
                self.assertEqual(pack_project.projectmod.load(source, voices)[0],
                                 pack_project.projectmod.load(json.dumps(packed), voices)[0])

    def test_unrepaired_name_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "name"):
            pack_project.pack('{"name": 5, "sounds": {"a": {"wave": "sine"}}}', "")

    def test_null_sound_and_file_errors(self):
        with self.assertRaisesRegex(ValueError, "null"):
            pack_project.pack('{"sounds":{"z":null}}', "")
        with tempfile.TemporaryDirectory() as folder:
            project = os.path.join(folder, "project.json")
            code = os.path.join(folder, "my_box.py")
            with open(project, "w") as f:
                f.write('{"sounds":{"a":{"wave":"sine"}}}')
            with open(code, "w") as f:
                f.write("")
            self.assertEqual(pack_project.main([project + "-missing", code, os.path.join(folder, "out")]), 1)
            self.assertEqual(pack_project.main([project, code, folder]), 1)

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
