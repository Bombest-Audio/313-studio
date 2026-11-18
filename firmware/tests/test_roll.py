"""A roll: with LIVE held and the beat playing, a pad that stays down plays again on every step and each hit is
recorded. Let go of the pad (or LIVE) and it stops (docs/box-ux.md A3).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box.roll import Roll, HOLD_MS  # noqa: E402

STEP = 0.125                     # seconds per step at 120 BPM


class RollTests(unittest.TestCase):
    def test_a_pad_just_pressed_does_not_roll_yet(self):
        """A normal tap can still be down when the next step arrives. It must stay one hit."""
        roll = Roll()
        roll.press(3, "hat", 1000)
        self.assertEqual(roll.due(1000 + HOLD_MS - 1, ()), [])

    def test_a_pad_held_long_enough_is_due_on_every_step(self):
        roll = Roll()
        roll.press(3, "hat", 1000)
        self.assertEqual(roll.due(1000 + HOLD_MS, ()), ["hat"])
        self.assertEqual(roll.due(1000 + HOLD_MS + 125, ()), ["hat"])

    def test_a_step_that_already_has_the_sound_is_left_to_the_beat(self):
        roll = Roll()
        roll.press(3, "hat", 0)
        self.assertEqual(roll.due(HOLD_MS, ("hat", "kick")), [])

    def test_letting_go_ends_the_roll(self):
        roll = Roll()
        roll.press(3, "hat", 0)
        roll.release(3, 300)
        self.assertEqual(roll.due(300, ()), [])
        self.assertEqual(roll.due(425, ()), [])

    def test_a_step_from_before_the_pad_came_up_still_rolls(self):
        """The loop was late: the release is handled first, then the steps that were due while the pad was down."""
        roll = Roll()
        roll.press(3, "hat", 0)
        roll.release(3, 600)
        self.assertEqual(roll.due(375, ()), ["hat"])
        self.assertEqual(roll.due(500, ()), ["hat"])
        self.assertEqual(roll.due(625, ()), [])

    def test_letting_go_of_everything_works_the_same_way(self):
        roll = Roll()
        roll.press(3, "hat", 0)
        roll.press(5, "kick", 0)
        roll.release_all(600)
        self.assertEqual(roll.due(500, ()), ["hat", "kick"])
        self.assertEqual(roll.due(625, ()), [])

    def test_live_coming_up_first_wins_over_a_later_pad_release(self):
        """Both waited in the queue. Whichever came first ends the roll."""
        roll = Roll()
        roll.press(3, "hat", 0)
        roll.release(3, 400)
        roll.release_all(300)
        self.assertEqual(roll.due(250, ()), ["hat"])
        self.assertEqual(roll.due(350, ()), [])

    def test_a_pad_release_after_live_came_up_does_not_stretch_the_roll(self):
        roll = Roll()
        roll.press(3, "hat", 0)
        roll.release_all(300)
        roll.release(3, 400)
        self.assertEqual(roll.due(350, ()), [])

    def test_pressing_a_pad_again_keeps_the_steps_of_its_first_hold(self):
        """Up and down again while the loop was busy: the steps of the first hold are still owed."""
        roll = Roll()
        roll.press(3, "hat", 0)
        roll.release(3, 400)
        roll.press(3, "hat", 500)
        self.assertEqual(roll.due(250, ()), ["hat"])
        self.assertEqual(roll.due(375, ()), ["hat"])
        self.assertEqual(roll.due(450, ()), [])        # between the two holds
        self.assertEqual(roll.due(625, ()), [])        # the second hold is not 200 ms old yet
        self.assertEqual(roll.due(750, ()), ["hat"])

    def test_two_pads_with_the_same_sound_roll_it_once(self):
        roll = Roll()
        roll.press(3, "hat", 0)
        roll.press(4, "hat", 0)
        self.assertEqual(roll.due(HOLD_MS, ()), ["hat"])

    def test_clear_drops_every_pad(self):
        roll = Roll()
        roll.press(3, "hat", 0)
        roll.press(5, "kick", 0)
        roll.clear()
        self.assertEqual(roll.due(HOLD_MS, ()), [])


class BoxRoll(BoxCase):
    def setUp(self):
        super().setUp()
        self.beat = self.engine.beat
        self.beat.clear()                          # an empty pattern, so every x below came from the roll

    def row(self, sound="kick"):
        return self.beat.pattern().get(sound, "." * 16)

    def hold_pad(self, n, seconds):
        self.hw.press_pad(n)
        self.box.run(seconds)
        self.hw.release_pad(n)
        self.box.run(0.02)

    def start_recording(self):
        self.key("PLAY")
        self.box.run(0.05)
        self.down("LIVE")

    def test_a_held_pad_lands_on_every_step_while_it_is_down(self):
        self.start_recording()
        self.hold_pad(0, 6 * STEP)
        self.assertGreaterEqual(self.row().count("x"), 5)
        self.assertIn("xxxxx", self.row())

    def test_each_rolled_step_is_heard(self):
        self.start_recording()
        before = len(self.hw.played)
        self.hold_pad(0, 6 * STEP)
        self.assertGreaterEqual(len(self.hw.played) - before, 5)

    def test_a_quick_tap_is_one_hit(self):
        self.start_recording()
        self.hold_pad(0, 0.06)
        self.box.run(4 * STEP)
        self.assertEqual(self.row().count("x"), 1)

    def test_the_roll_stops_when_the_pad_comes_up(self):
        self.start_recording()
        self.hold_pad(0, 5 * STEP)
        hits = self.row().count("x")
        self.box.run(4 * STEP)
        self.assertEqual(self.row().count("x"), hits)

    def test_the_roll_stops_when_live_comes_up_even_with_the_pad_down(self):
        self.start_recording()
        self.hw.press_pad(0)
        self.box.run(4 * STEP)
        self.up("LIVE")
        hits = self.row().count("x")
        self.box.run(4 * STEP)
        self.assertEqual(self.row().count("x"), hits)

    def test_no_roll_without_live(self):
        self.key("PLAY")
        before = len(self.hw.played)
        self.hold_pad(0, 6 * STEP)
        self.assertEqual(self.row().count("x"), 0)
        self.assertEqual(len(self.hw.played) - before, 1)

    def test_no_roll_while_the_beat_is_stopped(self):
        self.down("LIVE")
        before = len(self.hw.played)
        self.hold_pad(0, 6 * STEP)
        self.assertEqual(self.row().count("x"), 0)
        self.assertEqual(len(self.hw.played) - before, 1)

    def test_a_whole_roll_is_one_undo(self):
        self.start_recording()
        self.hold_pad(0, 6 * STEP)
        self.up("LIVE")
        self.assertGreater(self.row().count("x"), 1)
        self.down("SHIFT")
        self.key("LIVE")
        self.up("SHIFT")
        self.assertEqual(self.row().count("x"), 0)

    def test_the_take_counts_every_rolled_hit(self):
        self.start_recording()
        self.hold_pad(0, 6 * STEP)
        hits = self.row().count("x")
        self.up("LIVE")
        toast = self.engine.toasts.current(self.box.now_ms())
        self.assertEqual(toast[0], "+%d HITS" % hits)

    def test_a_step_that_is_already_on_is_not_played_twice(self):
        self.beat.pattern()["kick"] = "x" * 16     # the kick already plays on every step
        self.start_recording()
        before = len(self.hw.played)
        self.hw.press_pad(0)
        self.box.run(8 * STEP)
        played = len(self.hw.played) - before      # 1 for the press, then one per step from the beat alone
        self.assertLessEqual(played, 1 + 9)

    def test_a_late_loop_never_rolls_into_the_wrong_pattern(self):
        """If the loop stalls across the end of a bar, two steps fire at once: step 16 of the old pattern and
        step 1 of the new one. The roll must not write step 16 into the new pattern."""
        self.beat.add_empty()                      # pattern 2, empty
        self.beat.select(0)
        self.start_recording()
        self.hw.press_pad(0)
        self.beat.queue(1)                         # pattern 2 arrives when the bar ends
        while self.beat.step != 14:
            self.box.run(0.01)
        self.box.now += 2 * STEP                   # the loop stalls for two steps
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.beat.current, 1)
        self.assertEqual(self.beat.patterns[1].get("kick", "." * 16)[15], ".")
        self.assertEqual(self.beat.patterns[0]["kick"][15], "x")       # it went where it belongs

    def test_a_late_loop_does_not_leave_a_hole_in_the_roll(self):
        """Two steps fire at once after a stall. Both get their hit."""
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.box.now += 2 * STEP
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.beat.step, 7)
        self.assertEqual(self.row()[6:8], "xx")

    def test_after_a_stall_each_step_is_judged_by_its_own_time(self):
        """The pad went down just after step 5. Step 6 came 125 ms later, too soon to roll. Step 7 is fair."""
        self.start_recording()
        while self.beat.step != 4:
            self.box.run(0.01)
        self.hw.press_pad(0)
        self.box.run(0.01)                         # the press lands on step 5
        self.box.now += 2 * STEP                   # then the loop stalls over steps 6 and 7
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.beat.step, 6)
        self.assertEqual(self.row()[4:7], "x.x")

    # The loop can be late. A press or release then waits in the hardware's queue, stamped with the time it really
    # happened, and is handled before the steps that came due meanwhile. The roll goes by the stamp.
    def stall_from_step_5(self, let_go, steps_before_let_go):
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.box.now += steps_before_let_go * STEP
        let_go()
        self.box.now += (3 - steps_before_let_go) * STEP - 0.01
        self.engine.tick(self.box.now_ms())        # steps 7 and 8 come due together (the beat catches up two)

    def test_a_pad_let_go_before_a_stall_does_not_roll_into_it(self):
        self.stall_from_step_5(lambda: self.hw.release_pad(0), 0)
        self.assertEqual(self.row()[6:8], "..")

    def test_a_pad_let_go_late_in_a_stall_keeps_the_steps_it_was_down_for(self):
        self.stall_from_step_5(lambda: self.hw.release_pad(0), 2.5)
        self.assertEqual(self.row()[6:8], "xx")
        hits = self.row().count("x")
        self.box.run(3 * STEP)
        self.assertEqual(self.row().count("x"), hits)  # and then it has stopped

    def test_live_let_go_before_a_stall_does_not_roll_into_it(self):
        self.stall_from_step_5(lambda: self.hw.release_key("LIVE"), 0)
        self.assertEqual(self.row()[6:8], "..")

    def test_live_let_go_late_in_a_stall_keeps_the_steps_it_was_down_for(self):
        self.stall_from_step_5(lambda: self.hw.release_key("LIVE"), 2.5)
        self.assertEqual(self.row()[6:8], "xx")

    def test_inputs_are_handled_in_the_order_they_happened_not_the_order_they_were_read(self):
        """The hardware hands over pad events before key events. LIVE came up before the pad did."""
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        t = self.box.now_ms()
        self.hw._events = [("pad", 0, False, t + 300), ("key", "LIVE", False, t + 50)]
        self.box.now += 3 * STEP - 0.01
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.row()[6:8], "..")

    def test_undo_queued_with_the_release_takes_the_late_roll_hits_with_it(self):
        """LIVE up, then SHIFT + LIVE (undo), all waiting while the loop was busy. The steps that came due before
        LIVE came up belong to the take, so the undo must remove them too."""
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.box.now += 2.5 * STEP                 # steps 7 and 8 come due while the loop is busy
        self.hw.release_key("LIVE")
        self.box.now += 0.01
        self.hw.press_key("SHIFT")
        self.hw.press_key("LIVE")                  # undo
        self.box.now += 0.01
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.row().count("x"), 0)

    def test_the_hit_count_includes_steps_that_came_due_before_live_came_up(self):
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.box.now += 2.5 * STEP
        self.hw.release_key("LIVE")
        self.box.now += 0.01
        self.engine.tick(self.box.now_ms())
        toast = self.engine.toasts.current(self.box.now_ms())
        self.assertEqual(toast[0], "+%d HITS" % self.row().count("x"))

    def test_a_command_that_takes_a_long_time_does_not_leave_the_loop_on_old_time(self):
        """A mic recording stops the loop for two seconds inside one pass. What follows in that pass (timers, knobs,
        the screen, any message) must use the time after it."""
        def nap(msg):
            self.box.now += 2.0
        self.engine._commands["nap"] = nap
        self.box.link.command({"cmd": "nap"})
        before = self.box.now_ms()
        self.engine.tick(before)
        self.assertEqual(self.engine._now, before + 2000)

    def test_a_release_from_before_the_stall_is_handled_before_an_app_command_plays_the_late_steps(self):
        """A pad let go, then a long pass, then "stop" from the app. The late steps come after the release."""
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.hw.release_pad(0)
        self.box.now += 2 * STEP
        self.box.link.command({"cmd": "beat", "action": "stop"})
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.row()[6:8], "..")

    def test_a_long_stall_pauses_the_beat_so_a_held_roll_has_no_hole(self):
        """After a stall longer than two steps the beat does not skip ahead: it plays two late steps and carries
        on from the next one (sequencer.Beat.tick). No step number is ever missed, so a pad that stays down has a
        hit on every one of them."""
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.box.now += 1.0                        # a whole second: eight steps' worth of time
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.beat.step, 7)        # two late steps played, the rest of the time is simply gone
        self.box.run(4 * STEP)
        self.assertEqual(self.row()[6:11], "xxxxx")

    def test_many_inputs_queued_in_one_stall_still_play_at_most_two_late_steps(self):
        """The beat never fires a burst after a stall: two late steps, then it carries on. Catching up before each
        queued input must share that limit, not get a fresh one per input."""
        self.key("PLAY")
        while self.beat.step != 2:
            self.box.run(0.01)
        t = self.box.now_ms()
        self.hw._events = [("pad", 4, True, t + 500), ("pad", 4, False, t + 750),
                           ("pad", 5, True, t + 1000), ("pad", 5, False, t + 1250)]
        self.box.now += 1.3
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.beat.step, 4)

    def test_steps_already_due_come_before_a_command_from_the_app(self):
        """The loop was busy and the app sent "stop". The steps that came due before it are still part of the roll."""
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.box.now += 2 * STEP
        self.box.link.command({"cmd": "beat", "action": "stop"})
        self.engine.tick(self.box.now_ms())
        self.assertFalse(self.beat.playing)
        self.assertEqual(self.row()[6:8], "xx")

    def test_a_save_from_the_app_includes_roll_hits_that_were_already_due(self):
        import json
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.box.now += 2 * STEP
        self.box.link.command({"cmd": "save"})
        self.engine.tick(self.box.now_ms())
        saved = json.loads(self.box.read_disk("project.json"))
        self.assertEqual(saved["beat"]["patterns"][0]["kick"][6:8], "xx")

    def test_stopping_ends_a_roll_even_if_the_beat_starts_again_in_the_same_pass(self):
        """The app sends stop and play together (or PLAY is tapped twice quickly). The pad is still down from
        before, but the beat started again: a roll needs a new press."""
        self.start_recording()
        self.hw.press_pad(0)
        self.box.run(4 * STEP)
        self.box.link.command({"cmd": "beat", "action": "stop"})
        self.box.link.command({"cmd": "beat", "action": "play"})
        self.box.run(0.01)
        self.assertTrue(self.beat.playing)
        hits = self.row().count("x")
        self.box.run(6 * STEP)
        self.assertEqual(self.row().count("x"), hits)

    def test_a_save_held_on_the_box_includes_roll_hits_that_were_already_due(self):
        """SHIFT + PLAY reaches its half second during a late pass. The steps due before the save go in the file."""
        import json
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.hw.press_key("SHIFT")
        self.hw.press_key("PLAY")
        self.box.run(0.01)
        self.box.now += 0.6                        # the loop is busy while the half second runs out
        self.engine.tick(self.box.now_ms())
        saved = json.loads(self.box.read_disk("project.json"))
        self.assertEqual(saved["beat"]["patterns"][0]["kick"][6:8], "xx")

    def test_a_beat_restarted_in_a_late_pass_starts_on_the_next_pass(self):
        """Two late steps used up the pass. PLAY was tapped twice in it (stop, start). The new beat's first step
        must play on the very next pass, not one whole step later."""
        self.key("PLAY")
        while self.beat.step != 2:
            self.box.run(0.01)
        t = self.box.now_ms()
        self.hw._events = [("key", "PLAY", True, t + 300), ("key", "PLAY", False, t + 310),
                           ("key", "PLAY", True, t + 320), ("key", "PLAY", False, t + 330)]
        self.box.now += 0.34
        self.engine.tick(self.box.now_ms())
        self.assertTrue(self.beat.playing)
        self.assertEqual(self.beat.step, -1)       # started again, nothing played yet
        self.box.run(0.01)
        self.assertEqual(self.beat.step, 0)

    def test_the_pads_and_keys_are_read_before_the_serial_link(self):
        """hw.poll turns each event's raw time stamp into engine time using the `now` the pass started with.
        Reading the serial link first could take a while and make every stamp look earlier than it was."""
        order = []
        real_hw, real_link = self.hw.poll, self.box.link.poll

        def hw_poll(now):
            order.append("pads and keys")
            return real_hw(now)

        def link_poll():
            order.append("link")
            return real_link()
        self.hw.poll, self.box.link.poll = hw_poll, link_poll
        self.engine.tick(self.box.now_ms())
        self.assertEqual(order, ["pads and keys", "link"])

    def test_steps_the_pass_had_no_room_for_are_dropped_not_played_after_the_take_closed(self):
        """A very late pass: an early press uses up the two late steps, then LIVE comes up and an undo follows.
        The steps that were still due must not turn up on the next pass and put hits back after the undo."""
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        t = self.box.now_ms()
        self.hw._events = [("pad", 8, True, t + 500), ("pad", 8, False, t + 520),
                           ("key", "LIVE", False, t + 1000),
                           ("key", "SHIFT", True, t + 1010), ("key", "LIVE", True, t + 1020)]     # undo
        self.box.now += 1.1
        self.engine.tick(self.box.now_ms())
        self.assertEqual(self.row().count("x"), 0)
        self.box.run(0.5)
        self.assertEqual(self.row().count("x"), 0)

    def test_a_save_that_falls_due_with_an_input_stamped_this_instant_still_includes_the_due_steps(self):
        import json
        self.start_recording()
        self.hw.press_pad(0)
        while self.beat.step != 5:
            self.box.run(0.01)
        self.hw.press_key("SHIFT")
        self.hw.press_key("PLAY")
        self.box.run(0.01)
        self.box.now += 0.6
        self.hw._events = [("pad", 9, False, self.box.now_ms())]      # some other event, stamped exactly now
        self.engine.tick(self.box.now_ms())
        saved = json.loads(self.box.read_disk("project.json"))
        self.assertEqual(saved["beat"]["patterns"][0]["kick"][6:8], "xx")

    def test_a_muted_sound_still_rolls_out_loud_on_steps_it_already_has(self):
        """A pad you press always sounds, muted or not. The beat stays silent on a muted step, so the roll plays it."""
        self.beat.pattern()["kick"] = "x" * 16
        self.c.muted.add("kick")
        self.start_recording()
        before = len(self.hw.played)
        self.hw.press_pad(0)
        self.box.run(6 * STEP)
        self.assertGreaterEqual(len(self.hw.played) - before, 4)
        self.assertEqual(self.row(), "x" * 16)     # nothing new to record: every step was on already


if __name__ == "__main__":
    unittest.main()
