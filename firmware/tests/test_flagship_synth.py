"""The finished synth in firmware/examples/flagships: twelve notes and four chords, tuned by one KEY line. Three
projects share the one my_box.py: a warm lead, an electric piano and a video game sound.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import random
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT, BoxCase  # noqa: E402
from sim.simbox import SimBox  # noqa: E402
from box import hooks, project as projectmod, voicing  # noqa: E402

DRUMS = ("kick", "hat", "rim")
FIRST_CHORD = 12


def read(name):
    with open(os.path.join(ROOT, "examples", "flagships", name)) as f:
        return f.read()


def code_in(key):
    """my_box.py with its KEY line changed, as a student would change it."""
    code, count = re.subn(r'^KEY = "[^"]*"', 'KEY = "%s"' % key, read("melodic_synth.py"), flags=re.M)
    assert count == 1, "my_box.py has one KEY line"
    return code


class SynthCase(BoxCase):
    PROJECT = read("melodic_synth_project.json")
    MY_BOX = read("melodic_synth.py")

    def setUp(self):
        super().setUp()
        self.sounds = self.engine.project["sounds"]

    def tearDown(self):
        self.assertEqual(hooks.errors + self.box.link.messages("err"), [])
        self.assertFalse(hooks.paused())


class PlayingTest(SynthCase):
    def let_go(self):
        return {id(n) for notes in self.hw.released for n in notes}

    def test_a_chord_holds_while_a_melody_plays(self):
        self.hw.press_pad(FIRST_CHORD)
        self.box.run(1)
        chord = {id(n) for notes in self.hw.played for n in notes}
        for pad in (5, 7, 8, 6):
            self.pad(pad, 0.1)
        self.assertEqual(chord & self.let_go(), set())
        self.hw.release_pad(FIRST_CHORD)
        self.box.run(0.03)
        self.assertEqual(chord - self.let_go(), set())

    def test_knobs_shape_notes_and_drums_reset_afterward(self):
        for value in (0.0, 0.5, 1.0, 0.1):
            self.hw.turn_knob(0, value)
            self.hw.turn_knob(1, value)
            self.box.run(0.15)
        self.assertLess(self.sounds["n1"]["tone_hz"], 1500)
        self.assertLess(self.sounds["n1"]["decay_ms"], 600)
        for name in DRUMS:
            self.assertEqual((self.sounds[name]["tone_hz"], self.sounds[name]["decay_ms"]), (0, 5000), name)

    def test_a_closer_hand_is_brighter(self):
        before = self.sounds["n1"]["tone_hz"]
        self.box.run(0.2)
        self.assertEqual(self.sounds["n1"]["tone_hz"], before)       # nothing over the sensor changes nothing
        self.hw.hand_at(1.0)
        self.box.run(0.2)
        self.assertEqual(self.sounds["n1"]["tone_hz"], 6500)
        self.assertEqual(self.sounds["kick"]["tone_hz"], 0)

    def test_hand_leaves_each_voice_at_its_own_tone_once(self):
        self.sounds["n1"]["tone_hz"] = 1200
        self.sounds["chord2"]["tone_hz"] = 3400
        self.hw.hand_at(0.6)
        self.box.run(0.2)
        self.assertEqual(self.sounds["n1"]["tone_hz"], 4100)
        self.assertEqual(self.sounds["chord2"]["tone_hz"], 4100)
        self.hw.hand_at(0.05)
        self.box.run(0.2)
        self.assertEqual(self.sounds["n1"]["tone_hz"], 1200)
        self.assertEqual(self.sounds["chord2"]["tone_hz"], 3400)
        self.sounds["n1"]["tone_hz"] = 1800
        self.box.run(0.2)
        self.assertEqual(self.sounds["n1"]["tone_hz"], 1800)

    def test_knob_tone_returns_after_each_hand_visit(self):
        self.turn(0, 0.2)
        self.turn(0, 0.4)
        first = self.sounds["n1"]["tone_hz"]
        self.hw.hand_at(0.8)
        self.box.run(0.2)
        self.hw.hand_at(0)
        self.box.run(0.2)
        self.assertEqual(self.sounds["n1"]["tone_hz"], first)
        self.turn(0, 0.5)
        second = self.sounds["n1"]["tone_hz"]
        self.assertGreater(second, first)
        self.hw.hand_at(0.8)
        self.box.run(0.2)
        self.hw.hand_at(0)
        self.box.run(0.2)
        self.assertEqual(self.sounds["n1"]["tone_hz"], second)

    def test_live_records_a_melody_over_the_beat(self):
        self.key("PLAY")
        self.down("LIVE")
        self.box.run(0.7)
        self.pad(5)
        self.box.run(0.5)
        self.pad(7)
        self.up("LIVE")
        self.assertIn("n6", self.engine.beat.pattern())
        self.assertIn("n8", self.engine.beat.pattern())

    def test_random_playing(self):
        rng = random.Random(4)
        self.key("PLAY")
        held = set()
        for _ in range(400):
            pad = rng.randrange(16)
            if pad in held:
                self.hw.release_pad(pad)
                held.discard(pad)
            elif len(held) < 4:
                self.hw.press_pad(pad)
                held.add(pad)
            self.box.run(rng.random() * 0.2)

    def test_a_deleted_sound_does_not_stop_the_code(self):
        project = json.loads(self.PROJECT)
        del project["sounds"]["n5"]
        project["pads"][4] = None
        self.box.close()
        self.box = SimBox(project_text=json.dumps(project), my_box_text=self.MY_BOX)
        self.addCleanup(self.box.close)
        self.box.hw.hand_at(0.5)
        self.box.run(2)


class KeyTest(SynthCase):
    def start(self, project, key):
        """A new box with this project and key. Returns what the screen says for each pad."""
        self.box.close()
        self.box = SimBox(project_text=project, my_box_text=code_in(key))
        self.addCleanup(self.box.close)
        self.hw, self.engine = self.box.hw, self.box.engine
        self.box.run(1.7)
        self.sounds = self.engine.project["sounds"]
        texts = []
        self.engine.screen_text = lambda text, seconds: texts.append(text)
        for pad in range(16):
            self.pad(pad)
        return texts

    def test_the_three_projects(self):
        for name, labels in (("melodic_synth", "A2 C3 D3 E3 G3 A3 C4 D4 E4 G4 A4 C5 Am F C G"),
                             ("melodic_synth_keys", "E2 G2 A2 B2 D3 E3 G3 A3 B3 D4 E4 G4 Em C G D"),
                             ("melodic_synth_game", "C2 D2 E2 G2 A2 C3 D3 E3 G3 A3 C4 D4 Am F C G")):
            text = read(name + "_project.json")
            project, errors = projectmod.load(text, self.engine._kit_voices())
            self.assertEqual(errors, [], name)
            self.assertEqual(self.start(text, voicing.key_text(project["music"])), labels.split(), name)
            for sound, fields in json.loads(text)["sounds"].items():
                if sound in DRUMS:
                    continue
                now = self.sounds[sound]                                # the file already says what the code sets
                self.assertEqual((now.get("note"), now.get("pitch")), (fields.get("note"), fields.get("pitch")),
                                 "%s %s" % (name, sound))

    def test_every_key_gives_twelve_rising_notes_and_four_chords(self):
        for tonic in voicing.TONICS + ("Db", "G#"):
            for scale in voicing.SCALE_WORDS:
                key = "%s %s" % (tonic, scale)
                labels = self.start(self.PROJECT, key)
                self.assertEqual(hooks.errors + self.box.link.messages("err"), [], key)
                pitches = [self.sounds["n%d" % n]["pitch"] for n in range(1, 13)]
                self.assertEqual(pitches, sorted(set(pitches)), key)
                self.assertEqual(len(set(labels[FIRST_CHORD:])), 4, key)


if __name__ == "__main__":
    unittest.main()
