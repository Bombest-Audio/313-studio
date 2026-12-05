"""The sound presets: docs/presets.json is the single source, firmware/tools/make_presets.py writes lib/box/presets.py.
Checks the generated file is in sync, every preset is a sound the box's own validation takes without a word, and the
names are unique and generic. Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402
from box import presets  # noqa: E402
from box import project as projectmod  # noqa: E402
from box import validate  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tools"))
import make_presets  # noqa: E402

REPO = os.path.dirname(ROOT)
DATA = make_presets.load()
SYNTH_WAVES = ("sine", "triangle", "square", "saw", "pulse", "noise", "warm", "dirty", "organ", "chip_tri", "pulse12")
NOTE = re.compile(r"^[A-G](#|b)?[0-8]$")
# Brand and product names (and their model numbers) that must never name a preset or sit in its description.
BANNED = ("808", "909", "303", "tr-", "tb-", "juno", "moog", "roland", "korg", "yamaha", "hoover", "rhodes", "wurli",
          "hammond", "leslie", "nintendo", "nes", "gameboy", "game boy", "dx7", "minimoog", "prophet", "fruity")


def recipes():
    for p in DATA["presets"]:
        yield p["name"], p["sound"]


class GeneratedFile(unittest.TestCase):
    def test_presets_py_is_what_the_tool_writes_from_the_json(self):
        with open(make_presets.TARGET) as f:
            self.assertEqual(f.read(), make_presets.render(DATA),
                             "lib/box/presets.py is out of date: run python3 firmware/tools/make_presets.py")

    def test_the_box_gets_every_preset_with_the_same_fields(self):
        self.assertEqual(presets.names(), [p["name"] for p in DATA["presets"]])
        for name, sound in recipes():
            self.assertEqual(presets.fields(name), sound, name)
            self.assertEqual(presets.family(name), next(p["family"] for p in DATA["presets"] if p["name"] == name))
        self.assertEqual(list(presets.MOVES), [m["name"] for m in DATA["moves"]])

    def test_fields_is_a_fresh_copy_each_time(self):
        a = presets.fields("sub_bass")
        a["layer"]["volume"] = 0
        a["volume"] = 0
        self.assertNotEqual(presets.fields("sub_bass")["layer"]["volume"], 0)
        self.assertNotEqual(presets.fields("sub_bass")["volume"], 0)

    def test_an_unknown_name_gives_none_and_a_closest_name(self):
        self.assertIsNone(presets.fields("banjo"))
        self.assertIsNone(presets.family("banjo"))
        self.assertEqual(presets.closest("acid_bas"), "acid_bass")
        self.assertEqual(presets.closest("Sub Bass"), "sub_bass")

    def test_the_frozen_file_carries_no_descriptions_or_tags(self):
        with open(make_presets.TARGET) as f:
            text = f.read()
        for p in DATA["presets"]:
            self.assertNotIn(p["about"], text)
        self.assertNotIn("tags", text)

    def test_the_tool_refuses_a_broken_json(self):
        bad = json.loads(json.dumps(DATA))
        bad["presets"].append(dict(bad["presets"][0]))           # the same name twice
        with self.assertRaises(ValueError):
            make_presets.render(bad)
        bad = json.loads(json.dumps(DATA))
        bad["presets"][0]["name"] = "Big Bass"
        with self.assertRaises(ValueError):
            make_presets.render(bad)


class Names(unittest.TestCase):
    def test_names_are_unique_short_lowercase_tokens(self):
        names = [p["name"] for p in DATA["presets"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertGreaterEqual(len(names), 18)
        for n in names:
            self.assertRegex(n, r"^[a-z][a-z0-9_]{1,15}$")

    def test_names_and_words_are_generic(self):
        for p in DATA["presets"]:
            text = " ".join([p["name"], p["about"]] + p["tags"]).lower()
            for word in BANNED:
                self.assertNotRegex(text, r"(^|[^a-z0-9])" + re.escape(word) + r"($|[^a-z0-9])",
                                    "%s mentions %s" % (p["name"], word))

    def test_no_preset_shares_a_name_with_a_kit_drum_or_a_move(self):
        kit_file = os.path.join(ROOT, "CIRCUITPY", "sounds", "kit", "kit.json")
        drums = set()
        if os.path.exists(kit_file):
            with open(kit_file) as f:
                drums = set(json.load(f)["voices"])
        moves = set(presets.MOVES)
        for p in DATA["presets"]:
            self.assertNotIn(p["name"], drums)
            self.assertNotIn(p["name"], moves)

    def test_descriptions_are_one_short_plain_line(self):
        for p in DATA["presets"]:
            self.assertRegex(p["about"], r"^[a-z0-9][A-Za-z0-9 ,.'()+-]{5,79}$", p["name"])
            self.assertNotIn("\u2014", p["about"])
            self.assertNotIn("\u2013", p["about"])

    def test_the_contract_presets_are_there(self):
        names = set(presets.names())
        for n in ("sub_bass", "boom_bass", "pluck_bass", "acid_bass", "reese_bass", "chip_lead", "saw_lead",
                  "square_lead", "soft_pad", "string_pad", "organ", "ep_keys", "bell", "pluck", "stab", "chord_stab",
                  "riser", "zap", "laser"):
            self.assertIn(n, names)


class Recipes(unittest.TestCase):
    """Each preset is a sound the box takes as it is: the loader adds no error and changes no value, and a live set of
    the whole sound (what the app sends) is not refused."""

    def test_every_preset_loads_with_no_error_and_no_clamp(self):
        for name, sound in recipes():
            errors = []
            out = projectmod.normalize_sound(projectmod.clone(sound), name, errors)
            self.assertEqual(errors, [], name)
            for key, value in sound.items():
                if key in ("drop", "layer"):
                    for k, v in value.items():
                        self.assertEqual(out[key][k], v, "%s.%s.%s was changed" % (name, key, k))
                elif key not in ("note",):          # a note may be stored as its pitch too
                    self.assertEqual(out[key], value, "%s.%s was changed" % (name, key))

    def test_every_preset_passes_a_live_set(self):
        with open(os.path.join(ROOT, "CIRCUITPY", "project.json")) as f:
            raw = json.load(f)
        raw["sounds"]["slot"] = {"wave": "sine", "pitch": 220}
        p = projectmod.normalize(raw, [])
        for name, sound in recipes():
            err, _ = validate.checked_value(p, "sounds.slot", projectmod.clone(sound))
            self.assertIsNone(err, name)

    def test_fields_stay_in_the_contract_ranges(self):
        for name, s in recipes():
            self.assertIn(s["wave"], SYNTH_WAVES, name)
            if s["wave"] == "noise":
                self.assertIn("pitch", s, name + ": a noise preset gives its brightness in Hz")
            else:
                self.assertRegex(s["note"], NOTE, name)
                self.assertNotIn("pitch", s, name + ": presets give a note, not Hz")
            self.assertLessEqual(s.get("resonance", 0.7), 2.0, name + ": synth resonance is capped at 2")
            self.assertLessEqual(s.get("tone_hz", 0), 9700, name)
            self.assertIn(s.get("filter", "low"), ("low", "high", "band"), name)
            self.assertTrue(5 <= s.get("release_ms", 150) <= 3000, name)
            self.assertIsInstance(s.get("hold", False), bool, name)
            if s.get("drop"):
                self.assertTrue(-4 <= s["drop"]["octaves"] <= 6, name)
            if s.get("layer"):
                layer = s["layer"]
                self.assertIn(layer["wave"], SYNTH_WAVES, name)
                self.assertTrue(-24 <= layer["semis"] <= 24, name)
                self.assertNotIn("pitch", layer, name + ": a preset layer follows the note (semis)")

    def test_levels_leave_headroom(self):
        """A preset and its layer together stay near full scale at most. Rendered through the real synthio (boxsim) every
        preset peaks between about -8 and -13 dBFS, near the kit drums' -9."""
        for name, s in recipes():
            total = s["volume"] + (s["layer"]["volume"] if s.get("layer") else 0)
            self.assertLessEqual(total, 1.1, name)


if __name__ == "__main__":
    unittest.main()
