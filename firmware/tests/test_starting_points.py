"""The starting points: each example my_box.py runs on its own project file on the pretend box, and does what its
card says. Both files live in firmware/examples/ and the app imports them.
Run: python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402
from sim import simbox  # noqa: E402
from sim.fake_hardware import FakeHardware  # noqa: E402
from sim.simbox import SimBox  # noqa: E402
from box import hooks  # noqa: E402
from box import project as projectmod  # noqa: E402

EXAMPLES = os.path.join(ROOT, "examples")
STARTING_POINTS = ("addon_mod", "effects_box", "melodic_synth", "midi_controller", "pocket_synth", "rhythm_game",
                   "toolkit")
SCALE = (0, 2, 3, 5, 7, 8, 10)              # pocket_synth.py's minor scale


def read(name):
    with open(os.path.join(EXAMPLES, name)) as f:
        return f.read()


def boot(name, addons=()):
    """A pretend box running one starting point: its project file and its my_box.py. addons are plugged in first."""
    def hardware():
        hw = FakeHardware()
        for addon in addons:
            hw.plug_in(addon)
        return hw
    with mock.patch.object(simbox, "FakeHardware", hardware):
        box = SimBox(project_text=read(name + "_project.json"), my_box_text=read(name + ".py"))
    box.run(1.7)                            # past the boot text
    return box


def shown(box):
    cur = box.engine.toasts.current(box.now_ms())
    return cur[0] if cur else ""


def tap(box, n):
    box.hw.press_pad(n)
    box.run(0.03)
    box.hw.release_pad(n)
    box.run(0.03)


class EveryStartingPointTest(unittest.TestCase):
    def test_each_example_has_a_project_file(self):
        names = sorted(f[:-3] for f in os.listdir(EXAMPLES) if f.endswith(".py"))
        self.assertEqual(tuple(names), STARTING_POINTS)
        for name in names:
            self.assertTrue(os.path.exists(os.path.join(EXAMPLES, name + "_project.json")), name)

    def test_each_project_loads_without_errors(self):
        for name in STARTING_POINTS:
            with self.subTest(starting_point=name):
                p, errors = projectmod.load(read(name + "_project.json"))
                self.assertEqual(errors, [])
                self.assertEqual(p["personality"], name)

    def test_each_runs_on_its_project_with_no_hook_errors(self):
        for name in STARTING_POINTS:
            with self.subTest(starting_point=name):
                box = boot(name)
                self.addCleanup(box.close)
                for n in range(16):
                    tap(box, n)
                for key in ("PLAY", "PLAY"):
                    box.hw.press_key(key)
                    box.run(0.03)
                    box.hw.release_key(key)
                    box.run(0.03)
                box.hw.tilt_to(0.5, -0.5)
                box.hw.turn_knob(0, 0.9)
                box.run(3)
                self.assertEqual(hooks.errors + box.link.messages("err"), [])
                box.close()


class PocketSynthTest(unittest.TestCase):
    def setUp(self):
        self.box = boot("pocket_synth")
        self.addCleanup(self.box.close)

    def notes_of(self, n):
        before = len(self.box.hw.played)
        tap(self.box, n)
        return self.box.hw.played[before:]

    def test_one_synth_sound_and_no_beat(self):
        p = json.loads(read("pocket_synth_project.json"))
        self.assertEqual(list(p["sounds"]), ["synth"])
        self.assertTrue(all("x" not in steps for pattern in p["beat"]["patterns"] for steps in pattern.values()))
        self.box.run(3)
        self.assertEqual(self.box.hw.played, [])             # nothing plays until a pad is hit

    def test_a_pad_plays_one_note_from_the_scale(self):
        for n in (0, 3, 7, 15):
            hits = self.notes_of(n)
            self.assertEqual(len(hits), 1, "pad %d played %d sounds" % (n + 1, len(hits)))
            semitones = SCALE[n % 7] + 12 * (n // 7)
            self.assertAlmostEqual(hits[0][0].args[0], 110 * 2 ** (semitones / 12), places=3)

    def test_tilt_bends_the_next_note(self):
        self.box.hw.tilt_to(1.0, 0)
        hits = self.notes_of(0)
        self.assertAlmostEqual(hits[0][0].args[0], 110 * 2 ** (2 / 12), places=3)   # two semitones up

    def test_plays_without_a_tilt_sensor(self):
        self.box.hw.tilt_to(0.0, 0.0)                         # what a box with no motion sensor reads
        self.assertAlmostEqual(self.notes_of(0)[0][0].args[0], 110, places=3)


class MelodyGameTest(unittest.TestCase):
    """rhythm_game: one bar the box plays, one bar the player plays it back."""
    MELODY = ((4, 4), (6, 6), (8, 7), (10, 6), (12, 5), (14, 4))         # (step, pad) in pattern 1 of the project file

    def setUp(self):
        self.box = boot("rhythm_game")
        self.addCleanup(self.box.close)
        self.beat = self.box.engine.beat
        self.box.hw.press_key("PLAY")
        self.box.run(0.03)
        self.box.hw.release_key("PLAY")

    def run_to(self, pattern, step):
        """Run until the beat is on this step of this pattern."""
        for _ in range(1200):
            if (self.beat.current, self.beat.step) == (pattern, step):
                self.box.run(0.03)                              # the game's timer has seen the step
                return
            self.box.run(0.01)
        self.fail("the beat never got to pattern %d step %d" % (pattern + 1, step + 1))

    def play_back(self, melody):
        for step, pad in melody:
            self.run_to(1, step)
            tap(self.box, pad)
        self.run_to(0, 0)
        return shown(self.box)

    def test_listen_then_your_turn(self):
        self.assertTrue(self.beat.playing)
        self.run_to(1, 0)
        self.assertEqual(shown(self.box), "YOUR TURN")

    def test_the_screen_shows_the_pads_while_the_melody_plays(self):
        self.run_to(1, 0)
        self.run_to(0, 0)
        self.assertNotEqual(shown(self.box), "")                # the score, during the count-in
        for step, pad in self.MELODY:
            self.run_to(0, step)
            self.assertEqual(shown(self.box), "")
            self.assertEqual(self.box.engine._flash, {pad})

    def test_the_player_pattern_sounds_from_its_first_step(self):
        self.beat.set_step("n16", 0, pattern=1)
        self.run_to(0, 15)
        self.run_to(1, 0)
        self.assertIn(15, self.box.engine._flash)
        self.run_to(0, 0)
        self.assertNotIn(15, self.box.engine._flash)

    def test_timer_missing_a_melody_step_does_not_change_the_score(self):
        self.run_to(0, 3)
        with mock.patch.object(hooks, "run_timers"):
            self.run_to(0, 5)
        self.assertEqual(self.play_back(self.MELODY), "6 OF 6")

    def test_the_count_in_clears_before_the_first_note_at_max_tempo(self):
        self.beat.tempo = projectmod.TEMPO_MAX
        self.run_to(1, 0)
        self.run_to(0, 0)
        self.run_to(0, 4)
        self.assertEqual(shown(self.box), "")
        self.assertIn(4, self.box.engine._flash)

    def test_one_pattern_still_allows_a_player_turn(self):
        self.assertEqual(len(json.loads(read("rhythm_game_project.json"))["beat"]["patterns"]), 1)
        self.run_to(1, 0)
        self.assertEqual(shown(self.box), "YOUR TURN")

    def test_playing_it_back_scores_every_note(self):
        self.assertEqual(self.play_back(self.MELODY), "6 OF 6")

    def test_a_little_early_counts(self):
        early = tuple((step - 1, pad) for step, pad in self.MELODY)
        self.assertEqual(self.play_back(early), "6 OF 6")

    def test_a_missed_note_and_a_wrong_pad_do_not_count(self):
        self.assertEqual(self.play_back(self.MELODY[:3] + ((12, 0),)), "3 OF 6")

    def test_late_does_not_count(self):
        late = tuple((step + 1, pad) for step, pad in self.MELODY)
        self.assertEqual(self.play_back(late), "0 OF 6")

    def test_playing_along_with_the_box_does_not_count(self):
        for step, pad in self.MELODY:
            self.run_to(0, step)
            tap(self.box, pad)
        self.assertEqual(self.play_back(()), "0 OF 6")

    def test_play_starts_the_game_again_with_listen(self):
        self.run_to(1, 6)
        for _ in range(2):
            self.box.hw.press_key("PLAY")
            self.box.run(0.05)
            self.box.hw.release_key("PLAY")
            self.box.run(0.05)
        self.assertTrue(self.beat.playing)
        self.assertEqual(shown(self.box), "LISTEN")
        self.assertEqual(self.beat.current, 0)

    def test_the_melody_is_whatever_pattern_1_holds(self):
        self.run_to(1, 0)
        self.beat.patterns[0] = {"n9": "........x......."}
        self.run_to(0, 1)
        self.assertEqual(self.play_back(((8, 8),)), "1 OF 1")

    def test_the_count_in_is_not_part_of_the_tune(self):
        self.assertEqual(self.play_back(((0, 0), (1, 0)) + self.MELODY), "6 OF 6")

    def test_pad_16_drop_preserves_the_turn_and_the_score(self):
        self.run_to(0, 6)
        tap(self.box, 15)
        self.assertEqual(self.beat.current, 0)
        self.assertEqual(self.beat.queued, 1)
        self.run_to(1, 2)
        tap(self.box, 15)
        self.assertEqual(self.beat.current, 1)
        self.assertEqual(self.beat.queued, 0)
        self.assertEqual(self.play_back(self.MELODY), "6 OF 6")

    def test_play_from_the_app_restarts_with_listen(self):
        self.run_to(1, 5)
        self.box.send(cmd="beat", action="stop")
        self.box.send(cmd="beat", action="play")
        self.run_to(0, 0)
        self.assertEqual(shown(self.box), "LISTEN")
        self.assertEqual(self.beat.queued, 1)

    def test_empty_pad_one_does_not_add_an_invalid_sound_to_the_count_in(self):
        project = json.loads(read("rhythm_game_project.json"))
        project["pads"][0] = None
        self.box.disk(json.dumps(project), "project.json")
        self.box.reboot()
        self.beat = self.box.engine.beat
        self.box.send(cmd="beat", action="play")
        self.run_to(1, 0)
        self.assertNotIn(None, self.beat.pattern())
        self.assertEqual(shown(self.box), "YOUR TURN")


class AddonModTest(unittest.TestCase):
    def test_says_when_no_addon_is_plugged_in(self):
        box = boot("addon_mod")
        self.addCleanup(box.close)
        self.assertEqual(shown(box), "NO ADD-ON")
        self.assertEqual(box.engine.project["sounds"]["kick"].get("fx", 0), 0)

    def test_names_the_addon_and_turns_on_the_echo(self):
        box = boot("addon_mod", addons=("distance",))
        self.addCleanup(box.close)
        self.assertEqual(shown(box), "DISTANCE")
        self.assertGreater(box.engine.project["sounds"]["kick"]["fx"], 0)

    def test_pad_16_shows_the_next_addon(self):
        box = boot("addon_mod", addons=("touch", "weather"))
        self.addCleanup(box.close)
        self.assertEqual(shown(box), "TOUCH")
        tap(box, 15)
        self.assertEqual(shown(box), "WEATHER")

    def test_points_teams_to_sensor_read_examples(self):
        self.assertIn("See Add-ons in 313 Studio", read("addon_mod.py"))


class MidiControllerTest(unittest.TestCase):
    def test_midi_is_on_and_tilt_sends_the_mod_wheel(self):
        box = boot("midi_controller")
        self.addCleanup(box.close)
        self.assertTrue(box.engine.project["midi"]["enabled"])
        box.hw.tilt_to(-1.0, 0)
        box.run(0.2)
        self.assertIn((0xB0, 1, 127, 1), box.hw.midi)
        tap(box, 0)
        self.assertIn((0x90, 48, 100, 1), box.hw.midi)          # the bottom-left pad sends C3


class ExampleTextTest(unittest.TestCase):
    def test_no_dashes_or_company_names(self):
        fallback = [os.path.join("fallback", f) for f in os.listdir(os.path.join(EXAMPLES, "fallback"))]
        for f in [f for f in os.listdir(EXAMPLES) if f != "fallback"] + fallback:
            if not os.path.isfile(os.path.join(EXAMPLES, f)):
                continue
            text = read(f)
            with self.subTest(file=f):
                self.assertNotIn("—", text)
                self.assertNotIn("–", text)
                for word in ("bombest", "waveshare", "adafruit", "google", "anthropic"):
                    self.assertNotIn(word, text.lower())


if __name__ == "__main__":
    unittest.main()
