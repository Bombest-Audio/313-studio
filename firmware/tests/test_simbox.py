"""The real engine, run on a computer against a pretend box (firmware/sim). Run from the repo root:
    python3 -m unittest discover -s firmware/tests -v"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim.simbox import SimBox  # noqa: E402


class SimTestCase(unittest.TestCase):
    def setUp(self):
        self.box = SimBox()
        self.addCleanup(self.box.close)
        self.hw = self.box.hw
        self.link = self.box.link


class StartupTests(SimTestCase):
    def test_says_hello_with_the_project_name_and_sounds(self):
        hello = self.link.messages("hello")[0]["hello"]
        self.assertEqual(hello["format"], 1)
        self.assertIn("kick", hello["sounds"])
        self.assertEqual(self.hw.volume, self.hw.knob(2))

    def test_reports_plugged_in_addons(self):
        self.hw.plug_in("touch")
        self.box.send(cmd="hello")
        self.assertEqual(self.link.messages("hello")[-1]["hello"]["addons"], ["touch"])

    def test_reports_which_built_in_sensors_answered(self):
        self.assertEqual(self.link.messages("hello")[0]["hello"]["sensors"], [])   # the pretend box has none
        self.hw.sensors = ["motion", "hand"]
        self.box.send(cmd="hello")
        self.assertEqual(self.link.messages("hello")[-1]["hello"]["sensors"], ["motion", "hand"])


class PlayingTests(SimTestCase):
    def test_pad_press_plays_its_sound_and_reports_the_event(self):
        self.hw.press_pad(0)
        self.box.run(0.02)
        self.assertEqual(len(self.hw.played), 1)
        self.assertIn({"ev": "pad", "n": 0, "on": True}, self.link.sent)

    def test_each_pad_plays_a_different_sound_shape(self):
        for n in (0, 1):
            self.hw.press_pad(n)
            self.box.run(0.02)
            self.hw.release_pad(n)
            self.box.run(0.02)
        first, second = self.hw.played
        self.assertNotEqual(first[0].args, second[0].args)

    def test_a_low_pass_tone_uses_a_filter(self):
        self.box.send(**{"set": "sounds.kick.tone_hz", "v": 1500})
        self.hw.press_pad(0)
        self.box.run(0.02)
        self.assertIn("filter", self.hw.played[-1][0].settings)

    def test_a_kit_drum_plays_every_note_of_its_voice(self):
        self.hw.press_pad(1)
        self.box.run(0.02)
        voice = self.box.engine.kit["voices"]["snare"]
        self.assertEqual(len(self.hw.played[-1]), len(voice["notes"]))

    def test_closed_hat_chokes_open_hat(self):
        self.hw.press_pad(3)
        self.box.run(0.03)                    # the two pads share a thumb: sooner than 25 ms would be a brush
        self.hw.press_pad(2)
        self.box.run(0.02)
        self.assertTrue(self.hw.released)


class BeatTests(SimTestCase):
    def test_beat_steps_play_sounds_and_report_steps_while_watching(self):
        self.box.send(cmd="watch", on=True)
        self.box.send(cmd="beat", action="play")
        self.box.run(1.0)
        steps = [m["step"] for m in self.link.messages("step")]
        self.assertGreater(len(set(steps)), 4)
        self.assertGreater(len(self.hw.played), 3)

    def test_stop_stops_the_steps(self):
        self.box.send(cmd="beat", action="play")
        self.box.run(0.5)
        self.box.send(cmd="beat", action="stop")
        before = len(self.hw.played)
        self.box.run(1.0)
        self.assertEqual(len(self.hw.played), before)

    def test_muting_a_sound_removes_its_hits_from_the_beat(self):
        def hits_in_two_seconds(box):
            box.send(cmd="beat", action="play")
            box.run(2.0)
            return len(box.hw.played)

        loud = hits_in_two_seconds(self.box)
        quiet_box = SimBox()
        self.addCleanup(quiet_box.close)
        quiet_box.hw.press_key("MUTE")
        quiet_box.run(0.02)
        quiet_box.hw.press_pad(0)                      # pad 0 is the kick
        quiet_box.run(0.02)
        quiet_box.hw.press_key("MUTE")
        quiet_box.run(0.02)
        quiet_box.hw.played.clear()
        self.assertLess(hits_in_two_seconds(quiet_box), loud)


class LiveLinkTests(SimTestCase):
    def test_set_changes_the_live_project_and_is_acknowledged(self):
        self.box.send(**{"set": "sounds.kick.decay_ms", "v": 300})
        self.assertEqual(self.box.engine.project["sounds"]["kick"]["decay_ms"], 300)
        self.assertEqual(self.link.messages("ack")[-1], {"ack": "sounds.kick.decay_ms", "ok": True, "error": None})

    def test_unknown_setting_is_refused(self):
        self.box.send(**{"set": "sounds.kick.nonsense", "v": 1})
        ack = self.link.messages("ack")[-1]
        self.assertFalse(ack["ok"])
        self.assertNotIn("nonsense", self.box.engine.project["sounds"]["kick"])

    def test_tempo_and_pad_commands(self):
        self.box.send(**{"set": "beat.tempo", "v": 150})
        self.assertEqual(self.box.engine.beat.tempo, 150)
        self.box.send(cmd="pad", n=3, sound="clap")
        self.assertEqual(self.box.engine.project["pads"][3], "clap")

    def test_play_command_auditions_a_sound(self):
        self.box.send(cmd="play", sound="clap")
        self.assertEqual(len(self.hw.played), 1)

    def test_dump_returns_the_live_project(self):
        self.box.send(**{"set": "beat.tempo", "v": 111})
        self.box.send(cmd="dump")
        self.assertEqual(self.link.messages("project")[-1]["project"]["beat"]["tempo"], 111)

    def test_save_writes_project_json_that_loads_back(self):
        self.box.send(**{"set": "beat.tempo", "v": 133})
        self.box.send(cmd="save")
        self.assertTrue(self.link.messages("saved")[-1]["saved"])
        self.assertEqual(json.loads(self.box.read_disk("project.json"))["beat"]["tempo"], 133)

    def test_sensor_stream_runs_about_20_times_a_second_only_while_watching(self):
        self.box.run(0.5)
        self.assertEqual(self.link.messages("s"), [])
        self.box.send(cmd="watch", on=True)
        self.box.run(1.0)
        self.assertTrue(15 <= len(self.link.messages("s")) <= 25)


class ControlsTests(SimTestCase):
    def test_knob_turn_changes_the_mapped_sound_setting(self):
        self.hw.turn_knob(0, 1.0)
        self.box.run(0.1)                              # TONE sits at 0 (filter open) = top of the knob: caught
        self.hw.turn_knob(0, 0.9)
        self.box.run(0.1)
        self.assertAlmostEqual(self.box.engine.project["sounds"]["kick"]["tone_hz"], 8140)
        self.assertTrue(any(m["k"] == "tone" for m in self.link.messages("ev") if m.get("ev") == "knob"))

    def test_shift_fx_knob_drives_the_echo(self):
        self.hw.press_key("SHIFT")                           # knob 3 alone is the box volume
        self.box.run(0.05)
        self.hw.turn_knob(2, 0.0)
        self.box.run(0.1)
        self.hw.turn_knob(2, 1.0)
        self.box.run(0.1)
        self.assertEqual(self.hw.echo["mix"], 1)

    def test_shake_runs_its_action(self):
        self.box.send(**{"set": "moves.shake", "v": "clear"})
        self.box.engine.beat.set_step("kick", 0, True)
        self.hw.shake()
        self.box.run(0.05)
        self.assertFalse(self.box.engine.beat.is_on("kick", 0))
        self.assertIn({"ev": "shake"}, self.link.sent)

    def test_swipe_changes_pattern(self):
        self.hw.swipe("right")
        self.box.run(0.05)
        self.assertEqual(self.box.engine.beat.current, 1 if len(self.box.engine.beat.patterns) > 1 else 0)

    def test_demo_lock_turned_on_over_the_link_blocks_mode_keys(self):
        self.box.send(**{"set": "demo_lock", "v": True})
        self.hw.press_key("STEP")
        self.box.run(0.05)
        self.assertIsNone(self.box.engine.controls.mode)

    def test_midi_is_sent_only_when_enabled(self):
        self.hw.press_pad(0)
        self.box.run(0.02)
        self.assertEqual(self.hw.midi, [])
        self.box.send(**{"set": "midi.enabled", "v": True})
        self.hw.release_pad(0)
        self.box.run(0.02)
        self.hw.press_pad(0)
        self.box.run(0.02)
        self.assertEqual(self.hw.midi[-1], (0x90, 36, 100, 1))


class TeamCodeTests(unittest.TestCase):
    def make(self, code):
        box = SimBox(my_box_text=code)
        self.addCleanup(box.close)
        return box

    def test_a_pad_hook_runs(self):
        box = self.make("import box\n\n@box.on_pad\ndef hit(n):\n    box.beat.tempo = 100 + n\n")
        box.hw.press_pad(5)
        box.run(0.05)
        self.assertEqual(box.engine.beat.tempo, 105)

    def test_a_crashing_hook_sends_an_error_with_the_line_and_the_beat_goes_on(self):
        box = self.make("import box\n\n@box.on_pad\ndef hit(n):\n    box.beat.explode()\n")
        box.hw.press_pad(0)
        box.run(0.05)
        err = box.link.messages("err")[0]["err"]
        self.assertEqual(err["line"], 5)
        box.send(cmd="beat", action="play")
        box.run(0.5)
        self.assertTrue(box.hw.played)

    def test_a_broken_my_box_file_is_reported_and_the_box_still_plays(self):
        box = self.make("import box\ndef broken(:\n")
        box.run(0.05)
        self.assertTrue(box.link.messages("err"))
        box.hw.press_pad(0)
        box.run(0.05)
        self.assertEqual(len(box.hw.played), 1)

    def test_a_timer_hook_runs_on_schedule(self):
        box = self.make("import box\n\n@box.every(0.1)\ndef bump():\n    box.beat.tempo += 1\n")
        before = box.engine.beat.tempo
        box.run(1.0)
        self.assertTrue(8 <= box.engine.beat.tempo - before <= 11)
        self.assertEqual(box.link.messages("err"), [])


class MicTests(SimTestCase):
    def test_box_mic_recording_is_saved_and_reported(self):
        self.hw.mic_samples = [32768 + (4000 if i % 2 else -4000) for i in range(32000)]
        self.box.send(cmd="record", name="clap2")
        reply = self.link.messages("recorded")[-1]
        self.assertEqual(reply, {"recorded": "clap2", "ok": True, "error": None})
        self.assertEqual(self.box.read_disk("sounds/clap2.wav")[:4], b"RIFF")

    def test_a_silent_mic_is_reported(self):
        self.hw.mic_samples = [32768] * 32000
        self.box.send(cmd="record", name="quiet")
        self.assertFalse(self.link.messages("recorded")[-1]["ok"])

    def test_a_bad_name_is_refused(self):
        self.box.send(cmd="record", name="../evil")
        self.assertFalse(self.link.messages("recorded")[-1]["ok"])
        self.assertFalse(os.path.exists(os.path.join(self.box.root, "..", "evil.wav")))

    def test_a_recorded_clip_plays_through_the_clip_path(self):
        self.box.send(**{"set": "sounds.kick.wave", "v": "clip"})
        self.box.send(**{"set": "sounds.kick.clip", "v": "clap2.wav"})
        self.box.send(cmd="play", sound="kick")
        self.assertTrue(self.hw.clips[-1].endswith("/sounds/clap2.wav"))


if __name__ == "__main__":
    unittest.main()
