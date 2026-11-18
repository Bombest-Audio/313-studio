"""firmware/tools/box_check.py --hands asks a person to press every pad and key and turn every knob, and checks that
the box saw the right one each time (tools/box_hands_steps.py). Here a pretend person does it on the pretend box.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from sim.simbox import SimBox  # noqa: E402
import box_hands_steps  # noqa: E402

KEYS = ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE", "PLAY", "SHIFT", "LIVE")
KNOBS = ("TONE", "DECAY", "FX")


class Person:
    """Does what the box asks, a moment after it asks. Subclasses get things wrong on purpose."""

    def __init__(self, box):
        self.box = box
        self.asked = []
        self.todo = []                 # things to do on the next passes of the loop

    def say(self, text):
        self.asked.append(text)
        words = text.split()
        if words[0] == "PAD":
            n = self.pad_for(int(words[1]) - 1)
            self.todo += [lambda: self.box.hw.press_pad(n), lambda: self.box.hw.release_pad(n)]
        elif words[0] == "KEY":
            name = words[1]
            self.todo += [lambda: self.box.hw.press_key(name), lambda: self.box.hw.release_key(name)]
        elif words[0] == "KNOB":
            i = KNOBS.index(words[1])
            value = self.knob_at(words[2])
            self.todo += [lambda: self.box.hw.turn_knob(i, value)]

    def pad_for(self, n):
        return n

    def knob_at(self, end):
        """What the knob reads when turned all the way to this end ("LEFT" or "RIGHT")."""
        return 0.0 if end == "LEFT" else 1.0

    def act(self):
        if self.todo:
            self.todo.pop(0)()


class SwappedPads(Person):
    """A box whose first two pads are wired the wrong way round."""

    def pad_for(self, n):
        return {0: 1, 1: 0}.get(n, n)


class StuckPad(Person):
    """Pad 3 goes down and never comes back up."""

    def say(self, text):
        Person.say(self, text)
        if text == "PAD 3":
            self.todo.pop()                # drop the release


class ShortedPads(Person):
    """Pressing pad 5 also fires pad 6, as two shorted switches would."""

    def say(self, text):
        Person.say(self, text)
        if text == "PAD 5":
            self.todo[1:1] = [lambda: self.box.hw.press_pad(5)]
            self.todo.append(lambda: self.box.hw.release_pad(5))


class LosesInput(Person):
    """While pad 2 is asked for, the box's queue of presses overflows: some went missing."""

    def say(self, text):
        Person.say(self, text)
        if text == "PAD 2":
            self.todo.insert(0, lambda: self.box.hw._events.append(("lost_input",)))


class BouncyKey(Person):
    """The STEP key fires twice for one press."""

    def say(self, text):
        Person.say(self, text)
        if text == "KEY STEP":
            self.todo += [lambda: self.box.hw.press_key("STEP"), lambda: self.box.hw.release_key("STEP")]


class TouchesAPadWhileTurning(Person):
    def say(self, text):
        Person.say(self, text)
        if text == "KNOB DECAY LEFT":
            self.todo += [lambda: self.box.hw.press_pad(9), lambda: self.box.hw.release_pad(9)]


class StiffKnob(Person):
    def knob_at(self, end):
        return 0.0 if end == "LEFT" else 0.7


class BackwardsKnob(Person):
    """A pot wired the wrong way round: turning it left makes the reading go up."""

    def knob_at(self, end):
        return 1.0 if end == "LEFT" else 0.0


class Nobody(Person):
    def say(self, text):
        self.asked.append(text)


class HandsCheck(unittest.TestCase):
    def run_with(self, person_class, wait_ms=2000, each_ask=None):
        box = SimBox()
        self.addCleanup(box.close)
        box.run(1.7)
        self.box = box
        self.person = person_class(box)
        say = self.person.say
        if each_ask:
            def say(text):
                each_ask(box)
                self.person.say(text)

        def go(ms, each=None):
            for _ in range(int(ms // 10)):
                box.run(0.01)
                self.person.act()
                if each:
                    each()
        return box_hands_steps.run(box.engine, go, say, wait_ms=wait_ms)

    def failed(self, results):
        return [name for ok, name, got, want in results if not ok]

    def test_a_box_with_everything_working_passes(self):
        results = self.run_with(Person)
        self.assertEqual(self.failed(results), [])
        # nothing stuck, 16 pads, 8 keys, 3 knobs, nothing else answered
        self.assertEqual(len(results), 1 + 16 + 8 + 3 + 1)

    def test_it_asks_for_every_pad_key_and_knob_by_name(self):
        self.run_with(Person)
        asked = [text for text in self.person.asked if text.split()[0] in ("PAD", "KEY", "KNOB")]
        self.assertEqual(asked[0], "PAD 1")
        self.assertEqual(asked[15], "PAD 16")
        self.assertEqual([a.split()[1] for a in asked[16:24]], list(KEYS))
        self.assertEqual(asked[24:], ["KNOB TONE LEFT", "KNOB TONE RIGHT", "KNOB DECAY LEFT", "KNOB DECAY RIGHT",
                                      "KNOB FX LEFT", "KNOB FX RIGHT"])

    def test_two_pads_wired_the_wrong_way_round_are_caught_and_named(self):
        results = self.run_with(SwappedPads)
        wrong = [(name, got) for ok, name, got, want in results if not ok]
        self.assertEqual(wrong, [("pad 1", "pad 2 answered"), ("pad 2", "pad 1 answered")])

    def wrong(self, results):
        return [(name, got) for ok, name, got, want in results if not ok]

    def test_a_pad_that_stays_down_is_caught(self):
        """The first press is right, so only waiting for the release shows it."""
        results = self.run_with(StuckPad)
        self.assertEqual(self.wrong(results), [("pad 3", "pad 3 stayed down")])

    def test_a_press_that_fires_a_second_pad_is_caught_and_named(self):
        results = self.run_with(ShortedPads)
        self.assertEqual(self.wrong(results), [("pad 5", "pad 6 answered too")])

    def test_the_brush_rule_is_off_during_the_check_and_back_on_after(self):
        """In play, a second pad under the same thumb within 25 ms is ignored. Here that would hide a short."""
        seen = []
        self.run_with(Person, each_ask=lambda box: seen.append(box.hw.roll_off.on))
        self.assertEqual(set(seen), {False})
        self.assertTrue(self.box.hw.roll_off.on)

    def test_an_ask_during_which_input_was_lost_does_not_pass(self):
        results = self.run_with(LosesInput)
        self.assertEqual(self.wrong(results), [("pad 2", "the box lost some presses: run it again")])

    def test_a_key_that_fires_twice_for_one_press_is_caught(self):
        results = self.run_with(BouncyKey)
        self.assertEqual(self.wrong(results), [("key STEP", "key STEP answered too")])

    def test_a_press_nobody_asked_for_during_the_knobs_is_caught(self):
        results = self.run_with(TouchesAPadWhileTurning)
        self.assertEqual(self.wrong(results), [("nothing else answered", "pad 10 answered")])

    def test_a_knob_that_does_not_reach_the_top_is_caught(self):
        results = self.run_with(StiffKnob)
        wrong = [(name, got) for ok, name, got, want in results if not ok]
        self.assertEqual(wrong[0], ("knob TONE", "left 0.00, right 0.70"))
        self.assertEqual(self.failed(results), ["knob TONE", "knob DECAY", "knob FX"])

    def test_a_knob_wired_backwards_is_caught_and_named(self):
        """It reaches both ends, so only the order shows it: left must read low, right must read high."""
        results = self.run_with(BackwardsKnob)
        wrong = [(name, got) for ok, name, got, want in results if not ok]
        self.assertEqual([name for name, got in wrong], ["knob TONE", "knob DECAY", "knob FX"])
        self.assertIn("backwards", wrong[0][1])

    def test_a_knob_already_at_the_right_end_must_still_come_left_first(self):
        """Starting at one end must not count for half the check."""
        class OnlyRight(Person):
            def knob_at(self, end):
                return 1.0
        results = self.run_with(OnlyRight)
        self.assertEqual(self.failed(results), ["knob TONE", "knob DECAY", "knob FX"])

    def test_each_ask_becomes_a_sentence_that_says_where_to_look(self):
        self.assertEqual(box_hands_steps.describe("PAD 7"), "Press pad 7: second row, third from the left")
        self.assertEqual(box_hands_steps.describe("KEY SOUND"), "Press the SOUND key")
        self.assertEqual(box_hands_steps.describe("KNOB TONE LEFT"), "Turn the TONE knob all the way left")
        self.assertEqual(box_hands_steps.describe("KNOB FX RIGHT"), "Turn the FX knob all the way right")

    def test_with_nobody_there_every_press_times_out(self):
        results = self.run_with(Nobody, wait_ms=100)
        self.assertEqual(len(self.failed(results)), 16 + 8 + 3)
        self.assertEqual(results[1][2], "nothing happened")

    def test_the_presses_are_only_watched_not_acted_on(self):
        """PLAY must not start the beat and SHIFT + PLAY must not save: this is a check, not a session."""
        self.run_with(Person)
        self.assertFalse(self.box.engine.beat.playing)
        self.assertIsNone(self.box.engine.controls.mode)
        self.assertEqual(self.box.hw.played, [])

    def test_the_box_is_left_as_it_was(self):
        self.run_with(Person)
        self.box.hw.press_pad(0)
        self.box.run(0.05)
        self.assertEqual(len(self.box.hw.played), 1)            # pads play again afterwards


if __name__ == "__main__":
    unittest.main()
