"""on_pad, on_release and pad MIDI fire only when the pad is just played: at home, with LIVE held, or on a locked box
(docs/box-ux.md A7). Inside a mode the pad is doing a job, so team code does not hear it.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402

HOOKS = """import box

presses = []
releases = []
keys = []


@box.on_pad
def p(n):
    presses.append(n)


@box.on_release
def r(n):
    releases.append(n)


@box.on_key
def k(name):
    keys.append(name)
"""


def team():
    return sys.modules["my_box"]


class GatingTests(BoxCase):
    MY_BOX = HOOKS

    def setUp(self):
        super().setUp()
        self.box.send(**{"set": "midi.enabled", "v": True})

    def test_on_pad_at_home(self):
        self.pad(1)
        self.assertEqual((team().presses, team().releases), ([1], [1]))

    def test_on_pad_with_live_held(self):
        self.down("LIVE")
        self.pad(1)
        self.up("LIVE")
        self.assertEqual(team().presses, [1])

    def test_on_pad_not_in_a_mode(self):
        for mode in ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE"):
            with self.subTest(mode=mode):
                self.key(mode)
                self.pad(1)
                self.key(mode)                                 # leave
        self.assertEqual(team().presses, [])
        self.assertEqual(team().releases, [])

    def test_on_pad_not_while_a_mode_key_is_held(self):
        self.down("STEP")
        self.pad(3)
        self.up("STEP")
        self.assertEqual(team().presses, [])

    def test_shift_pad_is_quiet(self):
        self.down("SHIFT")
        self.pad(1)
        self.up("SHIFT")
        self.assertEqual(team().presses, [])
        self.assertEqual([m for m in self.hw.midi if m[0] == 0x90], [])

    def test_midi_only_when_played(self):
        self.pad(1)                                            # home: note 37
        self.key("STEP")
        self.pad(2)                                            # step mode: no note
        self.assertEqual([m[1] for m in self.hw.midi if m[0] == 0x90], [37])

    def test_release_pairs_across_a_mode_change(self):
        self.hw.press_pad(1)                                   # pressed at home: fires
        self.box.run(0.03)
        self.key("STEP")                                       # mode changes while the pad is down
        self.hw.release_pad(1)
        self.box.run(0.03)
        self.assertEqual((team().presses, team().releases), ([1], [1]))
        self.assertIn((0x80, 37, 0, 1), self.hw.midi)

    def test_release_of_a_quiet_press_is_quiet(self):
        self.key("STEP")
        self.hw.press_pad(1)
        self.box.run(0.03)
        self.key("STEP")                                       # back home while the pad is still down
        self.hw.release_pad(1)
        self.box.run(0.03)
        self.assertEqual(team().releases, [])
        self.assertEqual([m for m in self.hw.midi if m[0] == 0x80], [])

    def test_on_key_fires_for_every_key(self):
        self.key("STEP")
        self.key("PLAY")
        self.assertEqual(team().keys, ["STEP", "PLAY"])


class StarterTests(BoxCase):
    def test_starter_pad_16_is_silent_in_step_mode(self):
        self.key("STEP")
        self.pad(15)
        self.assertEqual(self.engine.beat.current, 0)          # the starter's "DROP!" next_pattern did not run
        self.assertNotEqual(self.box.display.snapshot()["big"], "DROP!")
        self.key("STEP")
        self.pad(15)
        self.assertEqual(self.big(), "DROP!")                  # at home it does


if __name__ == "__main__":
    unittest.main()
