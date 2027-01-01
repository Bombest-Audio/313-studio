"""The finished effects box in firmware/examples/flagships: eight sounds, four beats, and four effects that last while
their pad is held.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT, BoxCase  # noqa: E402
import box  # noqa: E402
from box import hooks, project as projectmod  # noqa: E402

CRUNCH, DUB, SLAP, LOFI = 12, 13, 14, 15
SETTINGS = ("drive", "lofi", "echo", "repeats", "time")


def read(name):
    with open(os.path.join(ROOT, "examples", "flagships", name)) as f:
        return f.read()


def now():
    """What every effect is set to."""
    return {name: round(getattr(box.effects, name), 3) for name in SETTINGS}


class EffectsBoxCase(BoxCase):
    PROJECT = read("effects_box_project.json")
    MY_BOX = read("effects_box.py")

    def setUp(self):
        super().setUp()
        self.beat = self.engine.beat

    def tearDown(self):
        self.assertEqual(hooks.errors + self.box.link.messages("err"), [])
        self.assertFalse(hooks.paused())

    def hold(self, pad):
        self.hw.press_pad(pad)
        self.box.run(0.03)

    def let_go(self, pad):
        self.hw.release_pad(pad)
        self.box.run(0.03)

    def shown(self):
        message = self.engine.toasts.current(self.box.now_ms())
        return message[0] if message else ""


class ProjectTest(EffectsBoxCase):
    def test_loads_without_errors(self):
        p, errors = projectmod.load(self.PROJECT, self.engine._kit_voices())
        self.assertEqual(errors, [])
        self.assertEqual(len(p["beat"]["patterns"]), 4)
        self.assertTrue(all(not s.get("fx") for s in p["sounds"].values()))     # dry until an effect is on

    def test_each_pad_from_1_to_8_makes_a_sound(self):
        for pad in range(8):
            before = len(self.hw.played)
            self.pad(pad)
            self.assertGreater(len(self.hw.played), before, pad)


class HoldTest(EffectsBoxCase):
    def test_each_effect_is_on_while_held_and_gone_after(self):
        before = now()
        for pad, name, changed in ((CRUNCH, "CRUNCH", {"drive", "lofi"}), (DUB, "DUB", {"echo", "repeats", "time"}),
                                   (SLAP, "SLAP", {"echo", "repeats", "time"}), (LOFI, "LO-FI", {"lofi"})):
            self.hold(pad)
            self.box.run(3)
            during = now()
            self.assertEqual({s for s in SETTINGS if during[s] != before[s]}, changed, name)
            self.assertEqual(self.shown(), name)
            self.let_go(pad)
            self.assertEqual(now(), before, name)
            self.assertEqual(self.shown(), "")

    def test_your_own_knob_settings_come_back(self):
        box.effects.set(drive=0.3, lofi=0.2, echo=0.25, repeats=0.7, time=0.4)
        before = now()
        for pads in ((CRUNCH,), (DUB,), (SLAP,), (LOFI,), (CRUNCH, DUB), (DUB, SLAP), (CRUNCH, LOFI, DUB, SLAP)):
            for release in (pads, pads[::-1]):
                for pad in pads:
                    self.hold(pad)
                self.box.run(0.5)
                self.assertNotEqual(now(), before)
                for pad in release:
                    self.let_go(pad)
                self.assertEqual(now(), before, (pads, release))

    def test_two_effects_add_up_and_the_newest_wins_a_clash(self):
        self.hold(CRUNCH)
        crunch = now()
        self.hold(LOFI)
        self.assertEqual(now()["drive"], crunch["drive"])
        self.assertGreater(now()["lofi"], crunch["lofi"])
        self.let_go(LOFI)
        self.assertEqual(now(), crunch)
        self.assertEqual(self.shown(), "CRUNCH")

    def test_letting_go_of_the_older_one_keeps_the_newer(self):
        self.hold(DUB)
        self.hold(SLAP)
        slap = now()
        self.let_go(DUB)
        self.box.run(0.5)
        self.assertEqual(now(), slap)

    def test_a_knob_turned_during_an_effect_that_leaves_it_alone_stays(self):
        self.turn(0, 0.0)
        self.hold(DUB)
        self.turn(0, 0.5)
        drive = now()["drive"]
        self.assertGreater(drive, 0.2)
        self.let_go(DUB)
        self.assertEqual(now()["drive"], drive)

    def test_changes_under_each_held_effect_return_on_release(self):
        for pad, setting, value in ((CRUNCH, "drive", 0.22), (DUB, "echo", 0.24),
                                    (SLAP, "time", 0.22), (LOFI, "lofi", 0.32)):
            old = getattr(box.effects, setting)
            self.hold(pad)
            setattr(box.effects, setting, value)
            self.box.run(0.25)
            self.assertNotAlmostEqual(getattr(box.effects, setting), value, msg=(pad, setting))
            self.let_go(pad)
            self.assertAlmostEqual(getattr(box.effects, setting), value, msg=(pad, setting))
            setattr(box.effects, setting, old)

    def test_changes_under_overlapping_effects_return_in_either_order(self):
        for release in ((CRUNCH, LOFI), (LOFI, CRUNCH)):
            self.hold(CRUNCH)
            self.hold(LOFI)
            box.effects.lofi = 0.27
            self.box.run(0.25)
            self.assertAlmostEqual(box.effects.lofi, 0.8)
            self.let_go(release[0])
            self.assertNotAlmostEqual(box.effects.lofi, 0.27)
            self.let_go(release[1])
            self.assertAlmostEqual(box.effects.lofi, 0.27)

    def test_release_catches_a_change_before_the_next_timer(self):
        self.hold(DUB)
        box.effects.echo = 0.21
        self.let_go(DUB)
        self.assertAlmostEqual(box.effects.echo, 0.21)

    def test_newer_effect_keeps_sounding_after_older_is_released(self):
        for release in ((DUB, SLAP), (SLAP, DUB)):
            self.hold(DUB)
            self.hold(SLAP)
            box.effects.echo = 0.2
            self.box.run(0.2)
            self.let_go(release[0])
            self.assertNotAlmostEqual(box.effects.echo, 0.2)
            self.let_go(release[1])
            self.assertAlmostEqual(box.effects.echo, 0.2)

    def test_real_knob_turn_during_crunch_returns_on_release(self):
        self.hold(CRUNCH)
        self.turn(0, 0.67)                # catch CRUNCH's drive setting through pickup
        self.turn(0, 0.2)
        self.box.run(0.25)
        self.assertAlmostEqual(box.effects.drive, 0.4)
        self.let_go(CRUNCH)
        self.assertAlmostEqual(box.effects.drive, 0.12, delta=0.02)

    def test_real_knob_turn_during_dub_returns_on_release(self):
        self.hold(DUB)
        self.down("SHIFT")               # SHIFT gives knob 3 its project effect mapping
        self.turn(2, 0.8)
        self.turn(2, 0.2)
        self.box.run(0.25)
        self.assertAlmostEqual(box.effects.echo, 0.4)
        self.up("SHIFT")
        self.let_go(DUB)
        self.assertAlmostEqual(box.effects.echo, 0.1, delta=0.02)

    def test_works_with_the_demo_lock_on(self):
        self.box.send(set="demo_lock", v=True)
        before = now()
        self.hold(CRUNCH)
        self.assertNotEqual(now(), before)
        self.let_go(CRUNCH)
        self.assertEqual(now(), before)


class DubTest(EffectsBoxCase):
    def test_lands_on_the_beat_at_every_tempo(self):
        for tempo in range(60, 181):
            self.beat.tempo = tempo
            self.hold(DUB)
            steps = now()["time"] * 1000 / self.beat.step_ms()
            self.assertAlmostEqual(steps, 3 if tempo >= 90 else 2, delta=0.01, msg=tempo)
            self.assertLessEqual(now()["time"], 0.5)
            self.let_go(DUB)

    def test_follows_a_tempo_change_while_held(self):
        self.hold(DUB)
        self.beat.tempo = 150
        self.box.run(0.15)
        self.assertAlmostEqual(now()["time"], 0.3)

    def test_rings_on_after_the_beat_stops(self):
        self.pad(8)
        self.box.run(1)
        self.hold(DUB)
        self.key("PLAY")
        self.box.run(2)
        self.assertFalse(self.beat.playing)
        self.assertGreater(self.hw.echo["mix"], 0.3)
        self.let_go(DUB)

    def test_a_tilt_adds_repeats(self):
        self.hold(DUB)
        level = now()["repeats"]
        self.hw.tilt_to(-1.0, 0)
        self.box.run(0.2)
        self.assertAlmostEqual(now()["repeats"], level + 0.3)
        self.hw.tilt_to(0, 0)
        self.box.run(0.2)
        self.assertEqual(now()["repeats"], level)
        self.let_go(DUB)


class BeatTest(EffectsBoxCase):
    def test_a_stopped_box_starts_the_beat_of_the_pad(self):
        for pad in (10, 8):
            self.pad(pad)
            self.assertTrue(self.beat.playing)
            self.assertEqual(self.beat.current, pad - 8)
            self.assertEqual(self.shown(), "BEAT %d" % (pad - 7))
            self.key("PLAY")

    def test_a_new_beat_waits_for_the_bar_to_end(self):
        self.pad(8)
        self.box.run(0.5)
        self.pad(11)
        self.assertEqual(self.beat.current, 0)
        self.box.run(2.4)
        self.assertEqual(self.beat.current, 3)

    def test_the_effect_name_stays_when_the_beat_changes(self):
        self.hold(CRUNCH)
        self.pad(9)
        self.assertEqual(self.shown(), "CRUNCH")
        self.let_go(CRUNCH)

    def test_random_playing_ends_with_your_settings(self):
        rng = random.Random(5)
        before, held = now(), set()
        for _ in range(500):
            pad = rng.randrange(16)
            if pad in held:
                self.hw.release_pad(pad)
                held.discard(pad)
            elif len(held) < 4:
                self.hw.press_pad(pad)
                held.add(pad)
            self.box.run(rng.random() * 0.2)
        for pad in held:
            self.hw.release_pad(pad)
        self.box.run(0.2)
        self.assertEqual(now(), before)


if __name__ == "__main__":
    unittest.main()
