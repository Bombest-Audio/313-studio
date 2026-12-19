"""Team code (my_box.py) can hand the box anything. A wrong kind of value must be refused on the student's own line,
with a message that says what to write instead, and must never be stored: stored, it stops the box later, far from
the line that caused it. A number that is only out of range is pulled into range, because knob and tilt sums
overshoot all the time (docs/box-api.md).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402

NOT_NUMBERS = ["high", None, True, [1], {"a": 1}, float("nan"), float("inf")]


class SoundSettings(BoxCase):
    def kick(self):
        return self.engine.project["sounds"]["kick"]

    def test_a_wrong_kind_of_value_is_refused_and_nothing_changes(self):
        before = dict(self.kick())
        for bad in NOT_NUMBERS:
            for setting in ("pitch", "decay", "attack", "tone", "volume", "fx"):
                with self.subTest(setting=setting, bad=bad):
                    with self.assertRaises(TypeError):
                        setattr(box.sounds["kick"], setting, bad)
                    self.assertEqual(self.kick(), before)

    def test_the_message_names_the_setting_and_what_it_got(self):
        with self.assertRaises(TypeError) as caught:
            box.sounds["kick"].pitch = "high"
        message = str(caught.exception)
        self.assertIn("pitch", message)
        self.assertIn("number", message)
        self.assertIn("'high'", message)

    def test_text_given_to_a_seconds_setting_is_not_repeated_a_thousand_times(self):
        """decay is seconds in code and ms in the project: "x" * 1000 is a 1000-letter string, not an error."""
        with self.assertRaises(TypeError):
            box.sounds["kick"].decay = "x"
        self.assertIsInstance(self.kick()["decay_ms"], (int, float))

    def test_a_number_out_of_range_is_pulled_into_range(self):
        kick = box.sounds["kick"]
        kick.pitch = 99999
        kick.decay = 0
        kick.volume = 3
        kick.tone = -5
        self.assertEqual(self.kick()["pitch"], 12000)
        self.assertEqual(self.kick()["decay_ms"], 5)
        self.assertEqual(self.kick()["volume"], 1)
        self.assertEqual(self.kick()["tone_hz"], 0)

    def test_a_good_value_is_stored_in_project_units(self):
        box.sounds["kick"].decay = 0.3
        box.sounds["kick"].pitch = 61.5
        self.assertAlmostEqual(self.kick()["decay_ms"], 300)
        self.assertEqual(self.kick()["pitch"], 61.5)


class PadAssign(BoxCase):
    def test_a_pad_number_that_does_not_exist_is_refused(self):
        before = list(self.engine.project["pads"])
        for bad in (16, -1, 1.5, "3", None, True):
            with self.subTest(n=bad):
                with self.assertRaises(ValueError) as caught:
                    box.pads.assign(bad, "kick")
                self.assertIn("0 to 15", str(caught.exception))
        self.assertEqual(self.engine.project["pads"], before)

    def test_an_unknown_sound_is_refused_and_the_message_lists_the_real_ones(self):
        with self.assertRaises(ValueError) as caught:
            box.pads.assign(3, "nope")
        self.assertIn("nope", str(caught.exception))
        self.assertIn("kick", str(caught.exception))

    def test_a_sound_name_or_none_is_stored(self):
        box.pads.assign(3, "kick")
        self.assertEqual(self.engine.project["pads"][3], "kick")
        box.pads.assign(3, None)
        self.assertIsNone(self.engine.project["pads"][3])


class BeatValues(BoxCase):
    def test_tempo_refuses_a_value_that_is_not_a_number(self):
        for bad in NOT_NUMBERS:
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError) as caught:
                    box.beat.tempo = bad
                self.assertIn("tempo", str(caught.exception))
        self.assertEqual(box.beat.tempo, 120)

    def test_swing_refuses_a_value_that_is_not_a_number(self):
        before = box.beat.swing
        for bad in NOT_NUMBERS:
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError) as caught:
                    box.beat.swing = bad
                self.assertIn("swing", str(caught.exception))
        self.assertEqual(box.beat.swing, before)

    def test_swing_out_of_range_is_pulled_into_range(self):
        box.beat.swing = 5
        self.assertEqual(box.beat.swing, 0.6)
        box.beat.swing = -1
        self.assertEqual(box.beat.swing, 0)

    def test_a_pattern_edit_with_a_sound_that_is_not_there_is_refused(self):
        """Gemini writes "hihat" for the starter's hat_closed. Stored, it sat in the pattern and was never heard."""
        before = dict(box.beat.pattern())
        for edit in (lambda: box.beat.set_step("hihat", 2, True), lambda: box.beat.toggle("hihat", 2),
                     lambda: box.beat.set_step(0, 2, True)):
            with self.assertRaises(KeyError) as caught:
                edit()
            self.assertIn("no sound called", str(caught.exception))
            self.assertIn("hat_closed", str(caught.exception))
        self.assertEqual(box.beat.pattern(), before)
        box.beat.set_step("hat_closed", 3, True)
        self.assertTrue(box.beat.is_on("hat_closed", 3))

    def test_a_step_outside_0_to_15_is_refused_with_its_range(self):
        before = dict(box.beat.pattern())
        for step in (16, -1, 2.5, "4"):
            with self.subTest(step=step):
                with self.assertRaises(ValueError) as caught:
                    box.beat.set_step("kick", step, True)
                self.assertIn("0 to 15", str(caught.exception))
                with self.assertRaises(ValueError):
                    box.beat.toggle("kick", step)
        with self.assertRaises(ValueError):
            box.beat.sounds_at(16)
        self.assertEqual(box.beat.pattern(), before)
        self.assertEqual(box.beat.sounds_at(-1), [])          # box.beat.step just after PLAY
        self.assertFalse(box.beat.is_on("kick", -1))

    def test_a_beat_with_bad_swing_asked_for_still_plays(self):
        try:
            box.beat.swing = "lots"
        except TypeError:
            pass
        self.key("PLAY")
        self.box.run(0.6)
        self.assertGreater(box.beat.step, 0)


class MidiValues(BoxCase):
    def test_a_value_past_127_is_pulled_into_range_not_wrapped_to_0(self):
        """box.midi.cc(1, box.motion.tilt_x() * 64 + 64) gives 128 at full tilt. Wrapped, that sent 0: the
        controller jumped to the bottom at the top of the move."""
        box.midi.cc(1, 128)
        box.midi.note_on(200, 300)
        box.midi.cc(7, -5)
        box.midi.note_on(60, 127.9)
        self.assertEqual([m[1:3] for m in self.hw.midi], [(1, 127), (127, 127), (7, 0), (60, 127)])

    def test_a_value_that_is_not_a_number_is_refused(self):
        for bad in ("C4", None, True, float("nan")):
            with self.subTest(bad=bad):
                with self.assertRaises(TypeError) as caught:
                    box.midi.note_on(bad)
                self.assertIn("needs a number", str(caught.exception))
        self.assertEqual(self.hw.midi, [])


class ScreenText(BoxCase):
    def test_seconds_that_are_not_a_number_are_refused(self):
        with self.assertRaises(TypeError) as caught:
            box.screen.text("HI", "long")
        self.assertIn("seconds", str(caught.exception))
        self.box.run(0.3)                      # the screen still draws


HOOK = """import box


@box.on_pad
def hit(n):
    box.sounds["kick"].pitch = "high"
"""


class InAHook(BoxCase):
    MY_BOX = HOOK

    def test_the_error_points_at_the_students_line_and_the_box_keeps_playing(self):
        pitch = self.engine.project["sounds"]["kick"]["pitch"]
        self.pad(0)
        errors = self.box.link.messages("err")
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["err"]["line"], 6)
        self.assertIn("pitch needs a number", errors[0]["err"]["text"])
        self.assertEqual(self.engine.project["sounds"]["kick"]["pitch"], pitch)
        seen = len(self.box.link.messages("ev"))
        self.pad(1)
        self.key("PLAY")
        self.box.run(0.6)
        self.assertGreater(len(self.box.link.messages("ev")), seen)
        self.assertGreater(box.beat.step, 0)


if __name__ == "__main__":
    unittest.main()
