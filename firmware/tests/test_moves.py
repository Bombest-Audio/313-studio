"""Sound moves (word knobs: bright, punch, length, space, fat) and sound.tweak(). The app runs the same cases from
firmware/tests/fixtures/sound_moves.json, so the box and the page change a sound the same way.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402
from box import notes  # noqa: E402
from box import project as P  # noqa: E402

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "sound_moves.json")
with open(FIXTURE) as f:
    CASES = json.load(f)


def same(a, b):
    """Equal, with numbers equal to 1e-9 (the fixture is rounded already)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) < 1e-9
    return a == b


class Fixture(unittest.TestCase):
    def test_there_are_enough_cases_and_every_move_is_covered(self):
        self.assertGreaterEqual(len(CASES), 12)
        used = set(k for c in CASES for k in c["moves"])
        self.assertEqual(used, set(notes.MOVES))
        for c in CASES:
            self.assertEqual(sorted(c), ["after", "before", "moves"])

    def test_every_case(self):
        for i, c in enumerate(CASES):
            with self.subTest(case=i, moves=c["moves"]):
                errors = []
                moved = notes.apply_moves(copy.deepcopy(c["before"]), notes.check_moves(c["moves"], errors))
                self.assertEqual(errors, [])
                self.assertTrue(same(moved, c["after"]), (moved, c["after"]))

    def test_a_case_through_project_json_gives_the_same_sound(self):
        """moves in project.json run after the fields are read, so a file and tweak() agree."""
        for c in CASES:
            if c["before"]["wave"] == "kit":
                continue
            with self.subTest(moves=c["moves"]):
                errors = []
                s = P.normalize_sound(dict(copy.deepcopy(c["before"]), moves=c["moves"]), "s", errors)
                for key, want in c["after"].items():
                    if key == "layer" and want is not None:
                        for k, v in want.items():
                            self.assertTrue(same(s["layer"][k], v), (key, k, s["layer"][k], v))
                    else:
                        self.assertTrue(same(s[key], want), (key, s[key], want))


class Rules(unittest.TestCase):
    def test_moves_go_from_minus_3_to_3_in_whole_steps(self):
        errors = []
        self.assertEqual(notes.check_moves({"bright": 7, "punch": -1.4, "length": 0.5, "space": 0}, errors),
                         {"bright": 3, "punch": -1, "length": 1})
        self.assertEqual(len(errors), 1)

    def test_bad_values_and_shapes_are_said(self):
        for moves in ({"bright": "up"}, {"bright": True}, {"bright": float("inf")},
                      {"bright": float("-inf")}, [1, 2], "bright"):
            with self.subTest(moves=moves):
                errors = []
                self.assertEqual(notes.check_moves(moves, errors), {})
                self.assertTrue(errors)

    def test_moves_stack_from_the_sound_as_it_is_now(self):
        s = {"wave": "saw", "pitch": 110, "attack_ms": 1, "decay_ms": 300, "release_ms": 150, "tone_hz": 1000,
             "fx": 0, "drop": None, "layer": None, "volume": 0.8}
        notes.apply_moves(s, {"bright": 2})
        notes.apply_moves(s, {"bright": 2})
        self.assertEqual(s["tone_hz"], 4000)

    def test_fat_never_touches_a_kit_drum(self):
        s = {"wave": "kit", "pitch": 50, "decay_ms": 300, "layer": None}
        notes.apply_moves(s, {"fat": 3})
        self.assertIsNone(s["layer"])


class Tweak(BoxCase):
    PROJECT = json.dumps({"sounds": {"lead": {"wave": "square", "pitch": 220, "tone_hz": 1000, "decay_ms": 400}},
                          "pads": ["lead"]})

    def test_tweak_changes_the_sound(self):
        box.sounds["lead"].tweak(bright=2, length=1)
        s = self.engine.project["sounds"]["lead"]
        self.assertEqual((s["tone_hz"], s["decay_ms"]), (2000, 640.0))

    def test_a_wrong_move_says_the_closest_one_and_changes_nothing(self):
        before = dict(self.engine.project["sounds"]["lead"])
        with self.assertRaises(ValueError) as caught:
            box.sounds["lead"].tweak(brigth=1)
        self.assertIn("Did you mean bright?", str(caught.exception))
        with self.assertRaises(ValueError) as caught:
            box.sounds["lead"].tweak(lower=1)
        self.assertIn("note", str(caught.exception))
        self.assertEqual(self.engine.project["sounds"]["lead"], before)

    def test_fat_adds_a_layer_an_octave_down_that_plays(self):
        box.sounds["lead"].tweak(fat=1)
        self.pad(0)
        notes_ = self.hw.played[-1]
        self.assertEqual(len(notes_), 2)
        self.assertAlmostEqual(notes_[1].frequency, 110.0)


if __name__ == "__main__":
    unittest.main()
