"""The finished drum machine in firmware/examples/flagships: a verse and a hook, with a fill and a break to perform.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import json
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT, BoxCase  # noqa: E402
from box import hooks, project as projectmod  # noqa: E402

VERSE, HOOK, FILL, BREAK = 0, 1, 2, 3
FILL_PAD, BREAK_PAD, DROP_PAD, NEXT_PAD = 12, 13, 14, 15


def read(name):
    with open(os.path.join(ROOT, "examples", "flagships", name)) as f:
        return f.read()


class DrumMachineCase(BoxCase):
    PROJECT = read("drum_machine_project.json")
    MY_BOX = read("drum_machine.py")

    def setUp(self):
        super().setUp()
        self.beat = self.engine.beat
        self.texts = []
        show = self.engine.screen_text

        def keep(text, seconds):
            self.texts.append(text)
            show(text, seconds)
        self.engine.screen_text = keep

    def tearDown(self):
        self.assertEqual(hooks.errors + self.box.link.messages("err"), [])
        self.assertFalse(hooks.paused())

    def to_step(self, step):
        """Run until the beat next arrives at this step."""
        for _ in range(500):
            self.box.run(0.01)
            if self.beat.step == step:
                return
        self.fail("the beat never got to step %d" % step)

    def next_bar(self):
        self.to_step(15)
        self.to_step(1)

    def hold(self, pad):
        self.hw.press_pad(pad)
        self.box.run(0.03)

    def let_go(self, pad):
        self.hw.release_pad(pad)
        self.box.run(0.03)


class ProjectTest(DrumMachineCase):
    def test_loads_without_errors(self):
        p, errors = projectmod.load(self.PROJECT, self.engine._kit_voices())
        self.assertEqual(errors, [])
        self.assertEqual(len(p["beat"]["patterns"]), 4)
        self.assertEqual([p["pads"][n] for n in (FILL_PAD, BREAK_PAD, DROP_PAD, NEXT_PAD)],
                         ["fill", "break", "sub_drop", "next"])

    def test_knobs_shape_the_boom(self):
        boom = self.engine.project["sounds"]["boom"]
        for value, pitch, decay in ((0.0, 40, 150), (1.0, 90, 2000)):
            self.turn(0, 1 - value)                 # a knob does nothing until it has moved
            self.turn(1, 1 - value)
            self.turn(0, value)
            self.turn(1, value)
            self.assertAlmostEqual(boom["pitch"], pitch)
            self.assertAlmostEqual(boom["decay_ms"], decay)


class FillTest(DrumMachineCase):
    def test_stop_during_fill_returns_home_but_a_picked_fill_loops(self):
        self.key("PLAY")
        self.pad(FILL_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)
        self.key("PLAY")
        self.key("PLAY")
        self.assertEqual(self.beat.current, VERSE)
        self.down("PATTERN")
        self.pad(FILL)
        self.up("PATTERN")
        self.next_bar()
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)

    def test_stop_forgets_waiting_fill(self):
        self.key("PLAY")
        self.pad(FILL_PAD)
        self.key("PLAY")
        self.key("PLAY")
        self.pad(NEXT_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, HOOK)

    def test_pattern_pick_cancels_waiting_fill(self):
        self.key("PLAY")
        self.pad(FILL_PAD)
        self.down("PATTERN")
        self.pad(HOOK)
        self.up("PATTERN")
        self.next_bar()
        self.assertEqual(self.beat.current, HOOK)
        self.next_bar()
        self.assertEqual(self.beat.current, HOOK)

    def test_picking_current_pattern_cancels_waiting_fill(self):
        self.key("PLAY")
        self.pad(FILL_PAD)
        self.down("PATTERN")
        self.pad(VERSE)
        self.up("PATTERN")
        self.pad(NEXT_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, HOOK)

    def test_picking_fill_on_purpose_overrides_waiting_fill(self):
        self.key("PLAY")
        self.pad(FILL_PAD)
        self.down("PATTERN")
        self.pad(FILL)
        self.up("PATTERN")
        self.next_bar()
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)

    def test_starts_on_the_next_bar_and_lasts_one_bar_from_any_step(self):
        self.key("PLAY")
        for step in range(16):
            self.to_step(step)
            self.pad(FILL_PAD)
            self.assertEqual(self.beat.current, VERSE, step)
            self.next_bar()
            self.assertEqual(self.beat.current, FILL, step)
            self.next_bar()
            self.assertEqual(self.beat.current, VERSE, step)
        self.assertIn("FILL", self.texts)

    def test_fill_and_next_go_to_the_hook_in_either_order(self):
        self.key("PLAY")
        for pads, home in (((FILL_PAD, NEXT_PAD), HOOK), ((NEXT_PAD, FILL_PAD), VERSE)):
            self.to_step(4)
            for pad in pads:
                self.pad(pad)
            self.next_bar()
            self.assertEqual(self.beat.current, FILL)
            for _ in range(2):
                self.next_bar()
                self.assertEqual(self.beat.current, home)

    def test_next_during_the_fill(self):
        self.key("PLAY")
        self.to_step(4)
        self.pad(FILL_PAD)
        self.next_bar()
        self.pad(NEXT_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, HOOK)

    def test_a_stopped_beat_starts_with_the_fill(self):
        self.pad(FILL_PAD)
        self.assertTrue(self.beat.playing)
        self.assertEqual(self.beat.current, FILL)
        self.next_bar()
        self.assertEqual(self.beat.current, VERSE)

    def test_a_shake_plays_the_fill(self):
        self.key("PLAY")
        self.to_step(4)
        self.hw.shake()
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)

    def test_works_with_the_demo_lock_on(self):
        self.box.send(set="demo_lock", v=True)
        self.key("PLAY")
        self.to_step(4)
        self.pad(FILL_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)


class BreakTest(DrumMachineCase):
    def test_plays_while_the_pad_is_held(self):
        self.key("PLAY")
        self.to_step(6)
        self.hold(BREAK_PAD)
        self.assertEqual(self.beat.current, BREAK)
        self.next_bar()
        self.next_bar()
        self.assertEqual(self.beat.current, BREAK)
        self.let_go(BREAK_PAD)
        self.assertEqual(self.beat.current, VERSE)
        self.assertEqual(self.texts[-2:], ["BREAK", "VERSE"])

    def test_next_while_holding_the_break_waits_for_the_pad(self):
        self.key("PLAY")
        self.to_step(6)
        self.hold(BREAK_PAD)
        self.pad(NEXT_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, BREAK)
        self.let_go(BREAK_PAD)
        self.assertEqual(self.beat.current, HOOK)

    def test_a_fill_out_of_the_break(self):
        self.key("PLAY")
        self.to_step(6)
        self.hold(BREAK_PAD)
        self.pad(FILL_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, BREAK)
        self.let_go(BREAK_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)
        self.next_bar()
        self.assertEqual(self.beat.current, VERSE)

    def test_a_shake_waits_for_break_release(self):
        self.key("PLAY")
        self.hold(BREAK_PAD)
        self.hw.shake()
        self.next_bar()
        self.assertEqual(self.beat.current, BREAK)
        self.let_go(BREAK_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)

    def test_letting_go_with_a_fill_waiting(self):
        self.key("PLAY")
        self.to_step(3)
        self.hold(BREAK_PAD)
        self.pad(FILL_PAD)
        self.let_go(BREAK_PAD)
        self.assertEqual(self.beat.current, VERSE)
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)


class NextTest(DrumMachineCase):
    def test_next_after_picking_break(self):
        self.down("PATTERN")
        self.pad(BREAK)
        self.up("PATTERN")
        self.pad(NEXT_PAD)
        self.assertEqual(self.beat.current, HOOK)

    def test_pick_is_home_before_queued_bar(self):
        self.key("PLAY")
        self.down("PATTERN")
        self.pad(HOOK)
        self.up("PATTERN")
        self.pad(NEXT_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, VERSE)
        self.down("PATTERN")
        self.pad(HOOK)
        self.up("PATTERN")
        self.pad(FILL_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)
        self.next_bar()
        self.assertEqual(self.beat.current, HOOK)

    def test_boot_pattern_is_home(self):
        project = json.loads(self.PROJECT)
        project["beat"]["current"] = HOOK
        self.box.close()
        from sim.simbox import SimBox
        self.box = SimBox(project_text=json.dumps(project), my_box_text=self.MY_BOX)
        self.hw = self.box.hw
        self.engine = self.box.engine
        self.beat = self.engine.beat
        self.box.run(1.7)
        self.pad(FILL_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, HOOK)

    def test_pressing_it_twice_stays_in_the_verse(self):
        self.key("PLAY")
        self.to_step(4)
        self.pad(NEXT_PAD)
        self.pad(NEXT_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, VERSE)

    def test_changes_a_stopped_beat_at_once(self):
        self.pad(NEXT_PAD)
        self.assertEqual(self.beat.current, HOOK)
        self.assertFalse(self.beat.playing)

    def test_a_pattern_picked_another_way_becomes_home(self):
        self.beat.patterns.append({"kick": "x..............."})
        self.key("PLAY")
        self.beat.queue(4)
        self.next_bar()
        self.pad(FILL_PAD)
        self.next_bar()
        self.assertEqual(self.beat.current, FILL)
        self.next_bar()
        self.assertEqual(self.beat.current, 4)


class LongRunTest(DrumMachineCase):
    def test_random_transport_pattern_and_performance_presses_settle(self):
        rng = random.Random(17)
        self.key("PLAY")
        held_break = False
        for _ in range(180):
            move = rng.randrange(5)
            if move == 0:
                self.pad(FILL_PAD)
            elif move == 1:
                if held_break:
                    self.let_go(BREAK_PAD)
                else:
                    self.hold(BREAK_PAD)
                held_break = not held_break
            elif move == 2:
                self.pad(NEXT_PAD)
            elif move == 3:
                self.key("PLAY")
            else:
                self.down("PATTERN")
                self.pad(rng.choice((VERSE, HOOK)))
                self.up("PATTERN")
            self.box.run(rng.random() * 0.4)
        if held_break:
            self.let_go(BREAK_PAD)
        if not self.beat.playing:
            self.key("PLAY")
        self.box.run(8)
        self.assertIn(self.beat.current, (VERSE, HOOK))

    def test_a_song_chain_plays_through(self):
        song = [VERSE, VERSE, HOOK, FILL, HOOK, BREAK]
        self.beat.set_chain(song)
        self.key("PLAY")
        played = []
        for _ in range(12):
            self.to_step(1)
            played.append(self.beat.current)
            self.to_step(15)
        self.assertEqual(played, song * 2)

    def test_random_playing_ends_back_in_the_verse_or_the_hook(self):
        rng = random.Random(3)
        self.key("PLAY")
        held = set()
        for _ in range(600):
            pad = rng.randrange(16)
            if pad in held:
                self.hw.release_pad(pad)
                held.discard(pad)
            elif len(held) < 3:
                self.hw.press_pad(pad)
                held.add(pad)
            if rng.random() < 0.1:
                self.hw.turn_knob(rng.randrange(3), rng.random())
            self.box.run(rng.random() * 0.35)
        for pad in held:
            self.hw.release_pad(pad)
        self.box.run(8)
        self.assertIn(self.beat.current, (VERSE, HOOK))
        self.assertTrue(self.beat.playing)


if __name__ == "__main__":
    unittest.main()
