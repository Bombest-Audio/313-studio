"""The finished sampler in firmware/examples/flagships: eight slots to record into, four drums, and beats that play
the first two slots.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import math
import os
import random
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT, BoxCase  # noqa: E402
from box import hooks, project as projectmod  # noqa: E402

REC, CLEAR, PLAY, NEXT = 12, 13, 14, 15
RATE = 22050


def read(name):
    with open(os.path.join(ROOT, "examples", "flagships", name)) as f:
        return f.read()


def clap(hz=700):
    """A short loud sound, half a second into two seconds of mic hiss."""
    noise = random.Random(8)
    return [int(32751 + noise.gauss(0, 18) + (9000 * math.sin(2 * math.pi * hz * i / RATE) if 11000 < i < 14000 else 0))
            for i in range(2 * RATE)]


class SamplerCase(BoxCase):
    PROJECT = read("sampler_project.json")
    MY_BOX = read("sampler.py")

    def setUp(self):
        super().setUp()
        self.beat = self.engine.beat
        self.listen()

    def listen(self):
        """Give the pretend box a mic that takes two seconds, like the real one."""
        self.hw.mic_samples = clap()
        self.recorded_on = []
        real = self.hw.record_samples

        def record():
            self.recorded_on.append(self.beat.playing)
            self.box.now += 2.2
            return real()
        self.hw.record_samples = record

    def tearDown(self):
        self.assertEqual(hooks.errors + self.box.link.messages("err"), [])
        self.assertFalse(hooks.paused())

    def shown(self):
        message = self.engine.toasts.current(self.box.now_ms())
        return message[0] if message else ""

    def record(self, slot):
        """REC, then the slot, then wait for the count."""
        self.pad(REC)
        self.pad(slot - 1)
        self.box.run(2.6)

    def file(self, slot):
        return os.path.join(self.box.root, "sounds", "slot%d.wav" % slot)

    def played(self):
        """The slots played since the last look."""
        slots = [int(os.path.basename(path)[4]) for path in self.hw.clips]
        self.hw.clips.clear()
        return slots


class ProjectTest(SamplerCase):
    def test_loads_without_errors(self):
        p, errors = projectmod.load(self.PROJECT, self.engine._kit_voices())
        self.assertEqual(errors, [])
        self.assertEqual(p["pads"][:12], ["slot%d" % n for n in range(1, 9)] + ["kick", "snare", "hat", "clap"])
        for n in range(1, 9):
            self.assertEqual(p["sounds"]["slot%d" % n]["clip"], "slot%d.wav" % n)

    def test_the_drum_pads_play_and_the_knobs_reach_them(self):
        for pad in range(8, 12):
            before = len(self.hw.played)
            self.pad(pad)
            self.assertGreater(len(self.hw.played), before, pad)
        for knob, target in enumerate(("all.tone_hz", "all.decay_ms")):
            before = dict(self.engine.project["sounds"]["snare"])
            for value in (0.0, 1.0, 0.3):
                self.turn(knob, value)
            self.assertNotEqual(self.engine.project["sounds"]["snare"][target[4:]], before[target[4:]])


class RecordTest(SamplerCase):
    def test_it_counts_in_records_and_plays_with_no_laptop(self):
        self.pad(REC)
        self.assertEqual(self.shown(), "REC WHICH?")
        self.pad(3)
        said = []
        while not self.recorded_on:
            self.box.run(0.05)
            if self.shown() not in said:
                said.append(self.shown())
        self.assertEqual(said[-4:], ["SLOT 4: 3", "SLOT 4: 2", "SLOT 4: 1", "GOT CLIP"])
        self.assertTrue(os.path.exists(self.file(4)))
        self.played()
        self.pad(3)
        self.assertEqual(self.played(), [4])

    def test_a_recording_is_still_there_after_the_box_is_turned_off(self):
        self.record(2)
        self.box.reboot()
        self.hw, self.engine = self.box.hw, self.box.engine
        self.box.run(1.7)
        self.pad(1)
        self.assertEqual(self.played(), [2])
        self.assertEqual(self.shown(), "")

    def test_silence_says_so_and_keeps_what_was_there(self):
        self.record(1)
        with open(self.file(1), "rb") as f:
            before = f.read()
        self.hw.mic_samples = [32751] * (2 * RATE)
        self.record(1)
        self.assertEqual(self.shown(), "NO SOUND")
        with open(self.file(1), "rb") as f:
            self.assertEqual(f.read(), before)

    def test_picking_a_full_slot_cuts_the_recording_the_tap_played(self):
        self.record(1)
        self.pad(REC)
        self.pad(0)
        self.assertTrue(self.hw.clips_cut[-1].endswith("slot1.wav"))

    def test_the_beat_stops_while_it_records_and_comes_back(self):
        self.pad(PLAY)
        self.box.run(1)
        self.record(1)
        self.assertEqual(self.recorded_on, [False])
        self.assertTrue(self.beat.playing)
        self.pad(PLAY)
        self.record(1)
        self.assertFalse(self.beat.playing)             # it was stopped, so it stays stopped

    def test_rec_again_calls_it_off_before_and_during_the_count(self):
        self.pad(REC)
        self.pad(REC)
        self.assertEqual(self.shown(), "CANCELLED")
        self.pad(0)
        self.box.run(3)
        self.pad(REC)
        self.pad(0)
        self.box.run(0.7)
        self.pad(REC)
        self.box.run(3)
        self.assertEqual(self.recorded_on, [])

    def test_a_drum_does_not_use_up_the_rec_press(self):
        self.pad(REC)
        self.pad(8)
        self.pad(0)
        self.box.run(2.6)
        self.assertTrue(os.path.exists(self.file(1)))


class ClearTest(SamplerCase):
    def test_clear_empties_only_the_slot_you_pick(self):
        self.record(1)
        self.record(2)
        self.pad(CLEAR)
        self.assertEqual(self.shown(), "CLR WHICH?")
        self.pad(0)
        self.assertEqual(self.shown(), "1 EMPTY")
        self.assertEqual((os.path.exists(self.file(1)), os.path.exists(self.file(2))), (False, True))

    def test_an_empty_slot_says_it_is_empty(self):
        self.pad(6)
        self.assertEqual(self.shown(), "7 EMPTY")

    def test_a_clear_the_disk_refuses_does_not_say_empty(self):
        self.record(1)
        with patch.object(os, "remove", side_effect=OSError(30, "Read-only file system")):
            self.pad(CLEAR)
            self.pad(0)
        self.assertEqual(self.shown(), "NO SAVE")
        self.assertTrue(os.path.exists(self.file(1)))

    def test_a_forgotten_clear_or_rec_does_not_wait_for_the_next_tap(self):
        self.record(1)
        for pad in (CLEAR, REC):
            self.pad(pad)
            self.box.run(4)
            self.assertIn("WHICH?", self.shown())
            self.box.run(2)
            self.assertNotIn("WHICH?", self.shown())
            self.pad(0)
            self.box.run(3)
            self.assertTrue(os.path.exists(self.file(1)))
        self.assertEqual(len(self.recorded_on), 1)

    def test_play_and_next_call_off_a_clear(self):
        self.record(1)
        for pad in (PLAY, NEXT):
            self.pad(CLEAR)
            self.pad(pad)
            self.assertNotIn("WHICH?", self.shown())
            self.pad(0)
            self.assertTrue(os.path.exists(self.file(1)))

    def test_rec_after_clear_changes_your_mind(self):
        self.record(1)
        self.pad(CLEAR)
        self.pad(REC)
        self.pad(0)
        self.box.run(2.6)
        self.assertTrue(os.path.exists(self.file(1)))
        self.assertEqual(len(self.recorded_on), 2)


class BeatTest(SamplerCase):
    def test_the_first_two_slots_are_in_the_beat_as_soon_as_they_are_recorded(self):
        self.record(1)
        self.record(2)
        self.played()
        self.pad(PLAY)
        self.box.run(15 * self.beat.step_ms() / 1000)
        self.assertEqual(self.played(), [1, 2])

    def test_next_goes_round_the_beats_at_the_end_of_the_bar(self):
        self.pad(PLAY)
        for name, number in (("CHOP", 1), ("DRUMS", 2), ("BEAT", 0)):
            self.box.run(0.5)
            self.pad(NEXT)
            self.assertEqual(self.shown(), name)
            self.box.run(17 * self.beat.step_ms() / 1000)
            self.assertEqual(self.beat.current, number)

    def test_next_twice_in_a_bar_goes_two_beats_on(self):
        self.pad(PLAY)
        self.box.run(0.3)
        self.pad(NEXT)
        self.pad(NEXT)
        self.assertEqual(self.shown(), "DRUMS")
        self.box.run(2.5)
        self.assertEqual(self.beat.current, 2)

    def test_next_is_not_lost_when_a_recording_stops_the_beat(self):
        self.pad(PLAY)
        self.pad(REC)
        self.pad(2)
        while not self.recorded_on and self.box.now < 60:
            if self.beat.queued is None and self.beat.current == 0:
                self.pad(NEXT)
            self.box.run(0.01)
        self.box.run(0.1)
        self.assertTrue(self.beat.playing)
        self.assertEqual(self.beat.current, 1)

    def test_live_puts_a_recording_in_the_beat(self):
        self.record(5)
        self.pad(PLAY)
        self.box.run(1)
        self.down("LIVE")
        self.pad(4)
        self.up("LIVE")
        self.assertIn("x", self.beat.pattern()["slot5"])

    def test_random_play_never_breaks_it(self):
        dice = random.Random(313)
        for _ in range(300):
            pad = dice.choice([REC, CLEAR, PLAY, NEXT] + list(range(12)))
            self.pad(pad, hold=dice.uniform(0.01, 0.3))
            self.box.run(dice.uniform(0, 0.8))


if __name__ == "__main__":
    unittest.main()
