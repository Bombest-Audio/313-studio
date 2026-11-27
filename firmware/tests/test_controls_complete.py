"""Every knob and key on the box, played with only the Pico and the screen on the board (no sensors, no mic).
Pure-logic tests first, then the real engine on the pretend box. Run from the repo root:
    python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from sim.simbox import SimBox  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from boxcase import knob_test_project  # noqa: E402
from box import mapping  # noqa: E402
from box.controls import Controls  # noqa: E402
from box.sequencer import Beat  # noqa: E402

PADS = ["kick", "snare", "hat_closed", "hat_open"] + [None] * 12
KNOBS = {"tone": {"target": "selected.tone_hz", "min": 400, "max": 9000},
         "decay": {"target": "selected.decay_ms", "min": 20, "max": 1500},
         "fx": {"target": "fx.echo.mix", "min": 0, "max": 1}}


class ShiftKeyTests(unittest.TestCase):
    def test_shift_step_clears_instead_of_entering_step_mode(self):
        c = Controls()
        c.key_down("SHIFT", 0)
        self.assertEqual(c.key_down("STEP", 0), [("clear_sound",)])
        self.assertIsNone(c.mode)

    def test_shift_pattern_copies(self):
        c = Controls()
        c.key_down("SHIFT", 0)
        self.assertEqual(c.key_down("PATTERN", 0), [("copy_pattern",)])

    def test_shift_mute_unmutes_everything(self):
        c = Controls()
        c.muted.update({"kick", "snare"})
        c.key_down("SHIFT", 0)
        self.assertEqual(c.key_down("MUTE", 0), [("unmute_all",)])
        self.assertEqual(c.muted, set())

    def test_mode_keys_still_latch_without_shift(self):
        c = Controls()
        c.key_down("SHIFT", 0)
        c.key_up("SHIFT", 0)
        c.key_down("STEP", 0)
        self.assertEqual(c.mode, "STEP")

    def test_demo_lock_blocks_shift_functions(self):
        c = Controls()
        c.locked = True
        c.key_down("SHIFT", 0)
        self.assertEqual(c.key_down("STEP", 0), [("locked", "STEP")])


class KnobLayerTests(unittest.TestCase):
    def test_layers(self):
        c = Controls()
        self.assertEqual(c.knob_layer(), "normal")
        c.key_down("SHIFT", 0)
        self.assertEqual(c.knob_layer(), "shift")
        c.key_up("SHIFT", 0)
        c.key_down("TEMPO", 0)
        self.assertEqual(c.knob_layer(), "tempo")

    def test_tempo_layer_specs(self):
        c = Controls()
        c.key_down("TEMPO", 0)
        self.assertEqual(c.knob_spec(0, KNOBS)["target"], "beat.tempo")
        self.assertEqual(c.knob_spec(1, KNOBS)["target"], "beat.swing")
        self.assertEqual(c.knob_spec(2, KNOBS)["target"], "volume")   # knob 3 stays the volume

    def test_normal_layer_uses_the_project(self):
        self.assertEqual(Controls().knob_spec(1, KNOBS), KNOBS["decay"])
        self.assertEqual(Controls().knob_spec(2, KNOBS)["target"], "volume")

    def test_shift_gives_knob_3_the_project_fx_job(self):
        c = Controls()
        c.key_down("SHIFT", 0)
        self.assertEqual(c.knob_spec(2, KNOBS), KNOBS["fx"])


class KnobSmoothingTests(unittest.TestCase):
    def test_jitter_does_not_move_a_resting_knob(self):
        state = (None, None)
        shown = set()
        for i in range(200):
            state = mapping.steady(state[0], state[1], 0.5 + (0.004 if i % 2 else -0.004))
            if i > 20:
                shown.add(state[1])
        self.assertEqual(len(shown), 1)

    def test_ends_are_reached_exactly(self):
        state = (None, None)
        for _ in range(50):
            state = mapping.steady(state[0], state[1], 0.997)
        self.assertEqual(state[1], 1.0)
        for _ in range(50):
            state = mapping.steady(state[0], state[1], 0.003)
        self.assertEqual(state[1], 0.0)

    def test_a_real_turn_follows(self):
        state = mapping.steady(None, None, 0.2)
        for _ in range(30):
            state = mapping.steady(state[0], state[1], 0.6)
        self.assertAlmostEqual(state[1], 0.6, places=2)


class KnobLabelTests(unittest.TestCase):
    def test_labels_fit_the_big_line(self):
        cases = [("beat.tempo", 128, "128 BPM"), ("beat.swing", 0.3, "SWING 30%"), ("volume", 0.7, "VOL 70%"),
                 ("fx.echo.mix", 1, "ECHO 100%"), ("sounds.kick.tone_hz", 2400, "TONE 2400"),
                 ("sounds.kick.tone_hz", 0, "TONE OFF"), ("sounds.kick.decay_ms", 1500, "DECAY 1500"),
                 ("sounds.kick.volume", 1, "LEVEL 100%")]
        for path, value, text in cases:
            with self.subTest(path=path):
                self.assertEqual(mapping.knob_label(path, value), text)
                self.assertLessEqual(len(text), 10)
        self.assertEqual(mapping.knob_label("sounds.kick.pitch", 61.7, 2), "PITCH +2")


class BeatHelperTests(unittest.TestCase):
    def playing(self):
        b = Beat()
        b.play(0)
        b.tick(0)                        # step 0 at 0 ms; step 1 due at 125 ms (120 BPM)
        return b

    def test_nearest_step(self):
        b = self.playing()
        self.assertEqual(b.nearest_step(30), 0)
        self.assertEqual(b.nearest_step(100), 1)

    def test_nearest_step_when_stopped_is_zero(self):
        self.assertEqual(Beat().nearest_step(5000), 0)

    def test_clear_sound_leaves_the_others(self):
        b = Beat()
        b.set_step("kick", 0)
        b.set_step("snare", 4)
        b.clear_sound("kick")
        self.assertFalse(b.is_on("kick", 0))
        self.assertTrue(b.is_on("snare", 4))

    def test_copy_pattern(self):
        b = Beat()
        b.set_step("kick", 0)
        self.assertTrue(b.copy_pattern())
        self.assertEqual(b.current, 1)
        self.assertTrue(b.is_on("kick", 0))
        b.set_step("kick", 0, False)
        self.assertTrue(b.patterns[0]["kick"].startswith("x"))     # the copy is its own pattern

    def test_copy_stops_at_sixteen(self):
        b = Beat()
        for _ in range(15):
            b.copy_pattern()
        self.assertFalse(b.copy_pattern())
        self.assertEqual(len(b.patterns), 16)


class BoxTestCase(unittest.TestCase):
    def setUp(self):
        self.box = SimBox(project_text=knob_test_project())
        self.addCleanup(self.box.close)
        self.hw = self.box.hw
        self.engine = self.box.engine
        self.box.run(0.1)                                    # knobs read once at 0.5 (pickup baseline)

    def key(self, name):
        self.hw.press_key(name)
        self.box.run(0.03)
        self.hw.release_key(name)
        self.box.run(0.03)

    def turn(self, i, v):
        self.hw.turn_knob(i, v)
        self.box.run(0.05)

    def screen(self):
        self.box.run(0.11)                                   # the screen redraws 10 times a second
        return self.box.display.snapshot()


class TempoKnobTests(BoxTestCase):
    def test_tempo_mode_tone_knob_sets_bpm_and_shows_it(self):
        self.key("TEMPO")
        self.turn(0, 0.0)
        self.assertEqual(self.engine.beat.tempo, 60)
        self.turn(0, 1.0)
        self.assertEqual(self.engine.beat.tempo, 180)
        self.assertEqual(self.screen()["view"]["label"], ["180BPM", "inv"])
        self.assertEqual(self.engine.project["sounds"]["kick"]["tone_hz"], 0)    # the sound was left alone

    def test_tempo_mode_decay_knob_sets_swing(self):
        self.key("TEMPO")
        self.turn(1, 0.0)                                    # catch: swing sits at 0
        self.turn(1, 1.0)
        self.assertAlmostEqual(self.engine.beat.swing, 0.6)

    def test_leaving_tempo_mode_needs_a_new_move_before_tone_changes_the_sound(self):
        self.key("TEMPO")
        self.turn(0, 1.0)
        self.key("TEMPO")                                    # back to normal; the knob sits at 1.0 = TONE OFF
        self.box.run(0.1)
        self.assertEqual(self.engine.project["sounds"]["kick"]["tone_hz"], 0)
        self.turn(0, 0.5)
        self.assertGreater(self.engine.project["sounds"]["kick"]["tone_hz"], 0)


class VolumeKnobTests(BoxTestCase):
    def test_power_on_volume_is_where_knob_3_sits_with_no_takeover(self):
        self.assertEqual(self.engine.project["volume"], 0.5)            # the sim's knobs start at 0.5
        self.assertEqual(self.hw.volume, 0.5)
        self.assertIsNone(self.screen()["view"]["take"])                # quiet: no VOL flash at power-on

    def test_knob_3_alone_sets_the_box_volume(self):
        self.turn(2, 1.0)
        self.assertEqual(self.engine.project["volume"], 1.0)
        self.assertEqual(self.hw.volume, 1.0)
        take = self.screen()["view"]["take"]
        self.assertEqual((take["label"], take["value"]), ("VOL", "100%"))
        self.assertEqual(self.hw.echo.get("mix"), 0)         # the echo knob job was not used

    def test_knob_event_distinguishes_fixed_volume_from_a_project_mapping(self):
        self.box.send(**{"set": "knobs.fx", "v": {"target": "volume", "min": 0, "max": 1}})
        self.turn(2, 0.75)
        self.hw.press_key("SHIFT")
        self.box.run(0.05)
        self.turn(2, 0.9)
        events = [m for m in self.box.link.messages("ev") if m.get("ev") == "knob"]
        self.assertEqual([(m["t"], m["mapped"]) for m in events], [("volume", False), ("volume", True)])

    def test_knob_3_is_the_volume_in_tempo_mode_too(self):
        self.key("TEMPO")
        self.turn(2, 0.2)
        self.assertAlmostEqual(self.engine.project["volume"], 0.2, places=2)

    def test_shift_knob_3_runs_the_fx_job_and_letting_go_never_jumps_the_volume(self):
        self.turn(2, 0.3)
        self.assertAlmostEqual(self.engine.project["volume"], 0.3, places=2)
        self.hw.press_key("SHIFT")
        self.box.run(0.05)
        self.turn(2, 0.0)                                    # catch the echo (0) at the bottom
        self.turn(2, 1.0)
        self.assertGreater(self.hw.echo.get("mix"), 0)
        take = self.screen()["view"]["take"]
        self.assertEqual(take["label"], "ECHO")
        self.hw.release_key("SHIFT")
        self.box.run(0.05)
        self.turn(2, 0.95)                                   # far from 0.3: not caught, so no jump
        self.assertAlmostEqual(self.engine.project["volume"], 0.3, places=2)
        self.turn(2, 0.3)                                    # back on the volume: caught
        self.turn(2, 0.6)
        self.assertAlmostEqual(self.engine.project["volume"], 0.6, places=2)

    def test_the_app_setting_the_volume_holds_while_knob_3_rests(self):
        self.turn(2, 0.8)
        self.box.send(**{"set": "volume", "v": 0.4})
        self.box.run(0.5)                                    # power-on follow is used up: no jump back to 0.8
        self.assertAlmostEqual(self.engine.project["volume"], 0.4, places=2)


class ShiftKnobTests(BoxTestCase):

    def test_shift_tone_bends_pitch_from_where_it_was(self):
        self.hw.press_key("SHIFT")
        self.box.run(0.05)
        self.turn(0, 0.5)                                    # no move from the baseline: no change
        self.assertEqual(self.engine.project["sounds"]["kick"]["pitch"], 55)
        self.turn(0, 1.0)                                    # half a turn = +12 semitones
        self.assertAlmostEqual(self.engine.project["sounds"]["kick"]["pitch"], 110, places=1)
        take = self.screen()["view"]["take"]
        self.assertEqual((take["label"], take["value"]), ("PITCH", "+12"))
        self.turn(0, 0.5)
        self.assertAlmostEqual(self.engine.project["sounds"]["kick"]["pitch"], 55, places=1)

    def test_shift_decay_sets_the_sound_level(self):
        self.hw.press_key("SHIFT")
        self.box.run(0.05)
        self.turn(1, 0.0)                                    # the knob has not caught the level (0.9) yet: nothing
        self.assertEqual(self.engine.project["sounds"]["kick"]["volume"], 0.9)
        self.turn(1, 0.9)                                    # catch it
        self.turn(1, 0.0)
        self.assertEqual(self.engine.project["sounds"]["kick"]["volume"], 0)

    def test_shift_shows_the_s_mark(self):
        self.hw.press_key("SHIFT")
        self.box.run(0.15)
        self.assertTrue(self.screen()["view"]["marks"]["shift"])         # the mark in the right strip, not a label


class NormalKnobTests(BoxTestCase):
    def test_turning_a_knob_shows_its_value(self):
        self.turn(1, 0.22)                                   # catch: decay is 350 ms, about 0.22 of the knob
        self.turn(1, 1.0)
        take = self.screen()["view"]["take"]
        self.assertEqual((take["label"], take["value"]), ("DECAY", "1500MS"))   # a knob turn takes over the screen
        self.box.run(1.1)
        self.assertIsNone(self.screen()["view"]["take"])     # until a second after the last move

    def test_demo_lock_ignores_knobs(self):
        self.box.send(**{"set": "demo_lock", "v": True})
        self.turn(1, 1.0)
        self.assertEqual(self.engine.project["sounds"]["kick"]["decay_ms"], 350)


class ShiftKeyBoxTests(BoxTestCase):
    def test_shift_step_clears_the_selected_sound(self):
        self.assertTrue(self.engine.beat.is_on("kick", 0))
        self.hw.press_key("SHIFT")
        self.box.run(0.03)
        self.key("STEP")
        self.assertFalse(self.engine.beat.is_on("kick", 0))
        self.assertTrue(self.engine.beat.is_on("snare", 4))
        self.assertIsNone(self.engine.controls.mode)

    def test_shift_pattern_copies_into_a_new_pattern(self):
        self.hw.press_key("SHIFT")
        self.box.run(0.03)
        self.key("PATTERN")
        self.assertEqual(self.engine.beat.current, 1)
        self.assertTrue(self.engine.beat.is_on("kick", 0))
        self.box.run(0.15)
        self.assertEqual(self.screen()["big"], "COPY>PAT 2")

    def test_shift_mute_unmutes_all(self):
        self.key("MUTE")
        self.hw.press_pad(0)
        self.box.run(0.03)
        self.hw.release_pad(0)
        self.box.run(0.03)
        self.assertIn("kick", self.engine.controls.muted)
        self.key("MUTE")
        self.hw.press_key("SHIFT")
        self.box.run(0.03)
        self.key("MUTE")
        self.assertEqual(self.engine.controls.muted, set())

    def test_shift_play_still_saves(self):
        self.hw.press_key("SHIFT")
        self.box.run(0.03)
        self.key("PLAY")
        self.assertFalse(self.engine.beat.playing)
        self.assertIn(b"kick", self.box.read_disk("project.json"))


class ScreenRowTests(BoxTestCase):
    def test_mute_mode_shows_muted_pads(self):
        self.key("MUTE")
        self.hw.press_pad(1)
        self.box.run(0.15)
        cells = self.screen()["view"]["grid"]
        self.assertEqual(cells[1], "X")
        self.assertEqual(cells.count("X"), 1)

    def test_pattern_mode_shows_existing_patterns(self):
        self.engine.beat.copy_pattern()
        self.engine.beat.select(0)
        self.key("PATTERN")
        self.assertEqual(self.screen()["view"]["grid"][:4], "SOPB")     # current, exists, next free, beyond

    def test_step_row_is_every_sound_in_the_pattern(self):
        self.box.run(0.15)
        cells = self.screen()["steps"]
        want = [any(row[i] == "x" for row in self.engine.beat.pattern().values()) for i in range(16)]
        self.assertEqual(cells, want)


class LiveRecordTests(BoxTestCase):
    def test_a_hit_just_before_a_step_lands_on_it_and_is_not_doubled(self):
        self.engine.beat.tempo = 120                          # 0.125 s per step
        self.key("PLAY")                                      # step 0 plays now
        self.box.run(0.07)                                    # about 0.1 s in: nearer step 1
        self.hw.press_key("LIVE")
        self.box.run(0.01)
        before = len(self.hw.played)
        self.hw.press_pad(4)                                  # clap; nothing else is on step 1
        self.box.run(0.01)
        self.assertEqual(len(self.hw.played), before + 1)     # heard right away
        self.assertTrue(self.engine.beat.is_on("clap", 1))
        self.box.run(0.05)                                    # step 1 passes
        self.assertEqual(self.engine.beat.step, 1)
        self.assertEqual(len(self.hw.played), before + 1)     # not played a second time
        self.hw.release_pad(4)
        self.hw.release_key("LIVE")
        steps = []
        while len(steps) < 17:
            self.box.run(0.01)
            if not steps or steps[-1] != self.engine.beat.step:
                steps.append(self.engine.beat.step)
        self.assertGreater(len(self.hw.played), before + 1)   # next bar: the clap plays from the pattern

    def test_live_while_stopped_does_not_record(self):
        self.hw.press_key("LIVE")
        self.box.run(0.02)
        self.hw.press_pad(4)
        self.box.run(0.15)
        self.assertFalse(self.engine.beat.is_on("clap", 0))
        self.assertEqual(self.screen()["view"]["label"], ["LIVE", "plain"])      # REC only while the beat plays


class TeamMidiTests(unittest.TestCase):
    def test_box_midi_uses_the_project_channel(self):
        box = SimBox(my_box_text="import box\n\n@box.on_pad\ndef hit(n):\n    box.midi.note_on(60)\n    box.midi.cc(74, 10)\n")
        self.addCleanup(box.close)
        box.send(**{"set": "midi.channel", "v": 10})
        box.hw.press_pad(0)
        box.run(0.02)
        self.assertIn((0x90, 60, 100, 10), box.hw.midi)
        self.assertIn((0xB0, 74, 10, 10), box.hw.midi)


if __name__ == "__main__":
    unittest.main()
