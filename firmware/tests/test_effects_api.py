"""box.effects, box.knobs.one/two/three and a sound's .wave, from team code (docs/box-api.md).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402
from box import api, hooks, mapping, settings  # noqa: E402

NOT_NUMBERS = ["loud", True, [1], {"a": 1}, float("nan"), float("inf")]
NAMES = ("drive", "lofi", "echo", "repeats", "time")


def echo_gain(setting):
    """How loud Echo.c plays its buffer: min(2 * mix, 1). It stops using the buffer when 2 * mix is 0.01 or less."""
    return min(2 * setting, 1.0) if 2 * setting > 0.01 else None


class EffectsCase(BoxCase):
    def setUp(self):
        super().setUp()
        self.fx = self.engine.project["fx"]
        self.hw.set_echo = Mock(wraps=self.hw.set_echo)
        self.hw.set_dirt = Mock(wraps=self.hw.set_dirt)

    def sends(self):
        self.assertEqual(self.hw.set_echo.call_count, self.hw.set_dirt.call_count)
        return self.hw.set_echo.call_count


class EchoBackTests(EffectsCase):
    """Code turned the echo off. Whatever raises it again gets the repeats back."""

    def test_a_knob_brings_the_repeats_back(self):
        box.effects.set(echo=0.3, repeats=0.7)
        box.effects.echo = 0
        self.assertEqual(self.fx["echo"]["feedback"], 0)
        self.engine.settings.apply("fx.echo.mix", 0.3)
        self.assertEqual(self.fx["echo"], {"mix": 0.3, "time_ms": self.fx["echo"]["time_ms"], "feedback": 0.7})
        self.assertEqual(self.hw.echo["feedback"], 0.7)
        self.assertEqual(box.effects.repeats, 0.7)

    def test_the_app_brings_them_back(self):
        box.effects.set(echo=0)
        self.assertIsNone(self.engine.settings.set("fx.echo.mix", 0.4))
        self.assertEqual(self.fx["echo"]["feedback"], 0.4)

    def test_a_knob_on_the_quiet_side_does_not(self):
        box.effects.set(echo=0)
        self.engine.settings.apply("fx.echo.mix", mapping.ECHO_QUIET)
        self.assertEqual(self.fx["echo"]["feedback"], 0)

    def test_repeats_set_by_hand_meanwhile_win(self):
        box.effects.set(echo=0, repeats=0.7)
        self.engine.settings.set("fx.echo.feedback", 0.2)
        self.engine.settings.set("fx.echo.mix", 0.4)
        self.assertEqual(self.fx["echo"]["feedback"], 0.2)

    def test_no_repeats_stays_no_repeats_when_code_did_not_turn_the_echo_off(self):
        self.engine.settings.set("fx.echo.feedback", 0)
        self.engine.settings.set("fx.echo.mix", 0.4)
        self.assertEqual(self.fx["echo"]["feedback"], 0)

    def test_a_project_saved_while_it_was_off_gets_the_usual_repeats(self):
        box.effects.set(echo=0, repeats=0.7)
        again = settings.Settings(self.engine.project, self.engine.beat, self.hw, lambda: None)
        again.set("fx.echo.mix", 0.4)
        self.assertEqual(self.fx["echo"]["feedback"], settings.REPEATS)

    def test_the_repeats_of_the_project_come_back(self):
        self.engine.settings.set("fx.echo.mix", 0.3)
        self.engine.settings.set("fx.echo.feedback", 0.7)
        box.effects.echo = 0
        box.effects.echo = 0.3
        self.assertEqual(self.fx["echo"]["feedback"], 0.7)


class TypoCheckSafetyTests(EffectsCase):
    def test_code_that_takes_the_effects_apart_does_not_stop_the_box(self):
        def hook():
            del box.effects._repeats
        hooks.safe_call(hook)
        box.effects.set(echo=0)
        self.assertEqual(box.effects.repeats, 0.4)

    def test_a_check_that_raises_pauses_the_hook_only(self):
        def hook():
            pass
        was = hooks.typo_check
        hooks.typo_check = Mock(side_effect=MemoryError)
        try:
            hooks.safe_call(hook)
            hooks.fire_start()
        finally:
            hooks.typo_check = was
        self.assertIn("MemoryError", hooks.errors[0][2])


class SetTests(EffectsCase):
    def test_set_stores_every_value_and_sends_once(self):
        box.effects.set(drive=0.6, lofi=0.4, echo=0.3, repeats=0.5, time=0.3)
        self.assertEqual(self.sends(), 1)
        self.assertEqual((self.fx["drive"], self.fx["crush"]), (0.6, 0.4))
        self.assertEqual(self.fx["echo"], {"mix": 0.3, "time_ms": 300, "feedback": 0.5})
        self.assertEqual(self.hw.dirt, {"drive": 0.6, "crush": 0.4})
        self.assertEqual(self.hw.echo, {"mix": 0.3, "time_ms": 300, "feedback": 0.5})

    def test_the_same_values_again_send_nothing(self):
        for _ in range(3):
            box.effects.set(drive=0.6, echo=0.3)
            box.effects.drive = 0.6
        self.assertEqual(self.sends(), 1)
        box.effects.set()
        box.effects.set(echo=0)
        self.assertEqual(self.sends(), 2)

    def test_what_is_left_out_goes_back_to_its_default_and_time_stays(self):
        box.effects.set(drive=0.6, lofi=0.4, echo=0.3, repeats=0.8, time=0.4)
        box.effects.set(echo=0.2)
        self.assertEqual((self.fx["drive"], self.fx["crush"]), (0, 0))
        self.assertEqual(self.fx["echo"], {"mix": 0.2, "time_ms": 400, "feedback": 0.4})

    def test_out_of_range_is_pulled_into_range(self):
        box.effects.set(drive=5, lofi=-1, echo=9, repeats=2, time=60)
        self.assertEqual((self.fx["drive"], self.fx["crush"]), (1, 0))
        self.assertEqual(self.fx["echo"], {"mix": 0.5, "time_ms": 500, "feedback": 0.95})
        box.effects.time = 0
        self.assertEqual(self.fx["echo"]["time_ms"], 20)

    def test_no_echo_setting_turns_the_sound_itself_down(self):
        """Echo.c plays the sound itself at min(2 - 2 * mix, 1): above a mix of 0.5 it fades, and at 1 it is gone."""
        for echo in (0.3, 0.5, 0.9, 1, 50):
            box.effects.echo = echo
            self.assertEqual(min(2 - 2 * self.fx["echo"]["mix"], 1), 1)
            box.effects.set(echo=echo)
            self.assertEqual(min(2 - 2 * self.fx["echo"]["mix"], 1), 1)
        self.assertEqual(box.effects.echo, 0.5)

    def test_a_value_that_is_not_a_number_is_refused_and_nothing_changes(self):
        before = box.project.clone(self.fx)
        for name in NAMES:
            for bad in NOT_NUMBERS:
                with self.subTest(name=name, bad=bad):
                    with self.assertRaises(TypeError) as caught:
                        box.effects.set(**dict({"drive": 0.9}, **{name: bad}))
                    self.assertIn("%s needs a number" % name, str(caught.exception))
                    with self.assertRaises(TypeError):
                        setattr(box.effects, name, bad)
        self.assertEqual(self.fx, before)
        self.assertEqual(self.sends(), 0)

    def test_a_time_in_seconds_is_stored_as_clean_ms(self):
        for seconds, ms in ((0.45, 450), (0.29, 290), (0.333, 333)):
            box.effects.time = seconds
            self.assertEqual(self.fx["echo"]["time_ms"], ms)

    def test_a_typo_names_the_real_settings(self):
        with self.assertRaises(AttributeError) as caught:
            box.effects.crush
        for name in NAMES:
            self.assertIn(name, str(caught.exception))


class PropertyTests(EffectsCase):
    def test_each_property_reads_back_what_it_set(self):
        for name, value in (("drive", 0.5), ("lofi", 0.3), ("echo", 0.4), ("repeats", 0.6), ("time", 0.25)):
            setattr(box.effects, name, value)
            self.assertAlmostEqual(getattr(box.effects, name), value)

    def test_one_property_leaves_the_others_alone(self):
        before = box.project.clone(self.fx["echo"])
        box.effects.drive = 0.5
        self.assertEqual(self.fx["echo"], before)

    def test_echo_off_and_on_keeps_the_repeats(self):
        box.effects.set(echo=0.4, repeats=0.7)
        box.effects.echo = 0
        self.assertEqual(self.fx["echo"]["feedback"], 0)
        box.effects.echo = 0.4
        self.assertEqual(self.fx["echo"]["feedback"], 0.7)

    def test_repeats_set_to_0_on_purpose_stay_0(self):
        box.effects.set(echo=0.4, repeats=0)
        box.effects.echo = 0
        box.effects.echo = 0.4
        self.assertEqual(self.fx["echo"]["feedback"], 0)


    def test_with_the_echo_off_repeats_reads_what_will_come_back(self):
        box.effects.set(echo=0, repeats=0.5)
        self.assertEqual((box.effects.repeats, self.fx["echo"]["feedback"]), (0.5, 0))
        box.effects.echo = 0.3
        self.assertEqual((box.effects.repeats, self.fx["echo"]["feedback"]), (0.5, 0.5))

    def test_repeats_set_while_the_echo_is_off_wait_for_the_echo(self):
        for value, stored in ((0.6, 0.6), (0, 0), (9, 0.95)):
            box.effects.set(echo=0, repeats=0.2)
            box.effects.repeats = value
            self.assertEqual((box.effects.repeats, self.fx["echo"]["feedback"]), (stored, 0))
            box.effects.echo = 0.3
            self.assertEqual(self.fx["echo"]["feedback"], stored)

    def test_repeats_is_pulled_into_range_before_it_waits(self):
        box.effects.set(echo=0, repeats=2)
        self.assertEqual(box.effects.repeats, 0.95)


class TypoTests(EffectsCase):
    """Team code that sets a name that is not there hears about it."""
    MY_BOX = "import box\n"
    NAMES_AT_END = "Try one of: set, drive, lofi, echo, repeats, time"

    def run_hook(self, line):
        """Run one line as a team hook. Returns the messages it left."""
        hooks.reset()
        del self.box.link.sent[:]
        space = {"box": box}
        exec("@box.on_tap\ndef hook():\n    %s\n" % line, space)
        hooks.fire_tap()
        errors = [text.strip().split("\n")[-1] for _, _, text in hooks.errors]
        paused = hooks.paused()
        hooks.reset()
        return errors, paused

    def test_the_names_the_project_uses_are_refused_by_name(self):
        for name in ("crush", "feedback", "mix", "delay", "reverb", "distortion"):
            for line in ("box.effects.%s = 0.5", "x = box.effects.%s"):
                errors, paused = self.run_hook(line % name)
                self.assertIn("effects has no setting called %s. %s" % (name, self.NAMES_AT_END), errors[0])
                self.assertTrue(paused)

    def test_any_other_wrong_name_stops_the_hook_that_set_it(self):
        errors, paused = self.run_hook("box.effects.ehco = 0.5")
        self.assertEqual(errors, ["AttributeError: effects has no setting called ehco. %s" % self.NAMES_AT_END])
        self.assertTrue(paused)
        with self.assertRaises(AttributeError):                         # it is gone again
            box.effects.ehco
        self.assertEqual(self.run_hook("box.effects.echo = 0.5"), ([], False))

    def test_a_hook_that_crashed_is_not_blamed_on_the_next_one(self):
        errors, _ = self.run_hook("box.effects.ehco = 0.5; 1 / 0")
        self.assertEqual(len(errors), 1)
        self.assertIn("ZeroDivisionError", errors[0])
        self.assertEqual(self.run_hook("pass"), ([], False))

    def test_set_itself_cannot_be_replaced(self):
        errors, _ = self.run_hook("box.effects.set = 0.5")
        self.assertIn("box.effects.set needs brackets", errors[0])
        box.effects.set(drive=0.5)
        self.assertEqual(self.fx["drive"], 0.5)

    def test_a_wrong_name_inside_set_lists_the_real_ones(self):
        for line in ("box.effects.set(eco=0.5)", "box.effects.set(drive=0.2, reverb=0.5)"):
            errors, _ = self.run_hook(line)
            self.assertIn("effects has no setting called", errors[0])
            self.assertIn(self.NAMES_AT_END, errors[0])
        self.assertEqual(self.fx["drive"], 0)

    def test_the_likely_wrong_names_of_a_sounds_settings(self):
        for name in ("waveform", "tone_hz", "decay_ms", "attack_ms", "frequency", "level"):
            for line in ("box.sounds['kick'].%s = 1", "x = box.sounds['kick'].%s"):
                errors, _ = self.run_hook(line % name)
                self.assertIn("a sound has no setting called %s. Try one of: pitch, decay, attack, tone, volume, fx, wave"
                              % name, errors[0])                        # CPython may add "Did you mean"


class TopLevelTypoTests(BoxCase):
    MY_BOX = "import box\n\nbox.effects.ehco = 0.5\n\n\n@box.on_pad\ndef hit(n):\n    box.screen.text('HI')\n"

    def test_a_wrong_name_outside_a_hook_is_reported_and_no_hook_is_blamed(self):
        errors = [m["err"] for m in self.box.link.messages("err")]
        self.assertEqual([e["hook"] for e in errors], ["my_box.py"])
        self.assertIn("effects has no setting called ehco", errors[0]["text"])
        self.assertFalse(hooks.paused())


class GhostEchoTests(EffectsCase):
    def test_no_echo_keeps_the_echo_buffer_filling_too_quiet_to_hear(self):
        for _ in range(2):
            box.effects.set(echo=0.5, repeats=0.9)
            box.effects.set(echo=0, repeats=0.9)
            self.assertEqual(self.hw.echo["mix"], mapping.ECHO_QUIET)
            self.assertEqual(self.hw.echo["feedback"], 0)
        self.assertIsNotNone(echo_gain(mapping.ECHO_QUIET))             # Echo.c still writes its buffer
        self.assertLess(echo_gain(mapping.ECHO_QUIET), 10 ** (-38 / 20))

    def test_a_mix_of_0_005_is_where_the_c_code_stops(self):
        self.assertIsNone(echo_gain(0.005))

    def test_it_reads_as_0_in_code_and_on_the_screen(self):
        box.effects.set(echo=0)
        self.assertEqual(box.effects.echo, 0)
        self.assertEqual(mapping.knob_parts("fx.echo.mix", mapping.ECHO_QUIET), ("ECHO", "0%"))


class RestingKnobTests(EffectsCase):
    def setUp(self):
        super().setUp()
        self.engine.project["knobs"]["tone"] = {"target": "fx.drive", "min": 0, "max": 0.8}
        self.turn(0, 0.0)
        self.turn(0, 0.5)                                               # knob 1 has caught the drive and set it
        self.assertAlmostEqual(self.fx["drive"], 0.4)

    def test_a_resting_knob_does_not_undo_a_preset(self):
        box.effects.set(drive=0.7)
        self.turn(0, 0.52)                                              # the jitter of a hand near it
        self.turn(0, 0.45)
        self.assertEqual(self.fx["drive"], 0.7)
        self.turn(0, 0.95)                                              # turned past 0.7 (0.875): it has it again
        self.assertAlmostEqual(self.fx["drive"], 0.76)

    def test_nothing_changed_means_no_rearm(self):
        box.effects.set(drive=0.4)                                      # only the echo part changes
        self.assertTrue(self.engine.knobs.caught[0])
        box.effects.set(drive=0.4)
        self.assertTrue(self.engine.knobs.caught[0])


    def sweep(self, knob, start, end, seconds):
        for i in range(1, int(seconds * 100) + 1):
            self.hw.turn_knob(knob, start + (end - start) * i / (seconds * 100))
            self.box.run(0.01)
        self.box.run(0.05)

    def test_a_moving_effect_leaves_the_other_knobs_alone(self):
        self.engine.project["knobs"]["tone"] = {"target": "fx.echo.mix", "min": 0, "max": 0.5}   # knob 3 is the volume
        self.engine.project["knobs"]["decay"] = {"target": "all.decay_ms", "min": 80, "max": 1200}
        self.count = 0

        def wobble():
            self.count += 1
            box.effects.lofi = self.count % 25 / 50

        for period in (0.02, 0.05, 0.25):
            for seconds in (0.2, 0.5, 1.5):
                with self.subTest(period=period, seconds=seconds):
                    del hooks._timers[:]
                    for knob in (0, 1):                                 # a slow sweep, so each has its setting
                        self.sweep(knob, 0.0, 1.0, 0.5)
                        self.sweep(knob, 1.0, 0.0, 0.5)
                    self.assertEqual(self.fx["echo"]["mix"], 0)
                    hooks.every(period)(wobble)
                    self.sweep(0, 0.0, 1.0, seconds)
                    self.assertAlmostEqual(self.fx["echo"]["mix"], 0.5, places=2)
                    self.sweep(1, 0.0, 1.0, seconds)
                    self.assertAlmostEqual(self.engine.project["sounds"]["kick"]["decay_ms"], 1200, delta=6)
                    self.assertEqual(self.engine.knobs.arrow, ["", "", self.engine.knobs.arrow[2]])
        self.assertGreater(self.count, 100)

    def test_only_the_knob_that_drives_what_changed_must_catch_again(self):
        self.engine.knobs.caught = [True, True, True]
        box.effects.lofi = 0.3                                          # no knob drives it
        self.assertEqual(self.engine.knobs.caught, [True, True, True])
        box.effects.drive = 0.7
        self.assertEqual(self.engine.knobs.caught, [False, True, True])

    def test_rearm_with_nothing_to_go_by_is_every_knob(self):
        self.engine.knobs.caught = [True, True, True]
        self.engine.knobs.rearm()
        self.assertEqual(self.engine.knobs.caught, [False, False, False])


class KnobNameTests(BoxCase):
    def test_one_two_three_from_the_left(self):
        for i, v in enumerate((0.1, 0.2, 0.3)):
            self.hw.turn_knob(i, v)
        self.assertEqual((box.knobs.one, box.knobs.two, box.knobs.three), (0.1, 0.2, 0.3))
        self.assertEqual((box.knobs.tone, box.knobs.decay, box.knobs.fx), (0.1, 0.2, 0.3))


class WaveTests(BoxCase):
    def test_wave_reads_and_sets(self):
        self.assertEqual(box.sounds["kick"].wave, "kit")             # a drum from the kit reads "kit"
        for wave in ("saw", "triangle", "square", "noise", "sine"):
            box.sounds["kick"].wave = wave
            self.assertEqual(self.engine.project["sounds"]["kick"]["wave"], wave)

    def test_anything_else_is_refused_and_names_the_waves(self):
        for bad in ("clip", "sawtooth", "", None, 3, ["saw"]):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError) as caught:
                    box.sounds["kick"].wave = bad
                self.assertIn("sine, triangle, square, saw, noise", str(caught.exception))
        self.assertEqual(box.sounds["kick"].wave, "kit")

    def test_kit_is_not_a_wave_team_code_picks(self):
        """A kit drum needs the drum's name too, which only project.json (the app) sets."""
        with self.assertRaises(ValueError) as caught:
            box.sounds["kick"].wave = "kit"
        self.assertNotIn("kit", str(caught.exception).split("got")[0])

    def test_a_recording_has_no_wave_to_change(self):
        self.engine.project["sounds"]["ours"] = dict(self.engine.project["sounds"]["kick"], wave="clip", clip="a.wav")
        with self.assertRaises(ValueError) as caught:
            box.sounds["ours"].wave = "saw"
        self.assertIn("ours is a recording", str(caught.exception))
        self.assertEqual(box.sounds["ours"].wave, "clip")

    def test_a_typo_lists_wave_too(self):
        with self.assertRaises(AttributeError) as caught:
            box.sounds["kick"].waves
        self.assertIn("wave", str(caught.exception).split("Try one of")[1])


class NoEngineTests(unittest.TestCase):
    def setUp(self):
        api.bind(None)

    def test_everything_is_safe_without_an_engine(self):
        box.effects.set(drive=0.5, time=0.3)
        box.effects.echo = 0.2
        for name in NAMES:
            self.assertEqual(getattr(box.effects, name), 0)
        box.sounds["kick"].wave = "saw"
        self.assertEqual(box.sounds["kick"].wave, "sine")
        self.assertEqual((box.knobs.one, box.knobs.two, box.knobs.three), (0.0, 0.0, 0.0))
        with self.assertRaises(TypeError):
            box.effects.set(drive="loud")

    def test_the_engine_version(self):
        self.assertEqual(box.VERSION, "0.7.12")


if __name__ == "__main__":
    unittest.main()
