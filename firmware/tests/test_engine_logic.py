"""Tests for the hardware-free parts of the 313 engine. Run from the repo root:
    python3 -m unittest discover -s firmware/tests -v
They run on CPython; the same modules run on CircuitPython on the box."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CIRCUITPY = os.path.join(ROOT, "CIRCUITPY")
sys.path.insert(0, os.path.join(CIRCUITPY, "lib"))
sys.path.insert(0, CIRCUITPY)

import box  # noqa: E402
from box import hooks, mapping  # noqa: E402
from box import project as P  # noqa: E402
from box.controls import Controls  # noqa: E402
from box.link import LineDecoder, encode  # noqa: E402
from box.sequencer import Beat  # noqa: E402


def starter_text():
    with open(os.path.join(CIRCUITPY, "project.json")) as f:
        return f.read()


class ProjectSectionTests(unittest.TestCase):
    def load(self, extra):
        return P.load('{"sounds": {"a": {}}, "pads": ["a"], %s}' % extra)

    def test_good_logo_is_kept(self):
        rows = [0] * 31 + [2 ** 32 - 1]
        p, errors = self.load('"screen": {"logo": %s}' % rows)
        self.assertEqual(errors, [])
        self.assertEqual(p["screen"]["logo"], rows)

    def test_bad_logo_is_dropped_with_a_message(self):
        for bad in ("[1, 2, 3]", '"hi"', "[%s]" % ",".join(["-1"] * 32), "[%s]" % ",".join(["4294967296"] * 32)):
            p, errors = self.load('"screen": {"logo": %s}' % bad)
            self.assertIsNone(p["screen"]["logo"], bad)
            self.assertTrue(any("logo" in e for e in errors), bad)

    def test_boot_text_is_cut_to_fit_the_screen(self):
        p, _ = self.load('"screen": {"boot_text": "ABCDEFGHIJKLMNOP"}')
        self.assertEqual(p["screen"]["boot_text"], "ABCDEFGHIJ")

    def test_unknown_play_view_goes_back_to_grid(self):
        p, errors = self.load('"screen": {"play_view": "disco"}')
        self.assertEqual(p["screen"]["play_view"], "grid")
        self.assertTrue(errors)

    def test_crush_and_drive_are_clamped(self):
        p, errors = self.load('"fx": {"crush": 4, "drive": -1}')
        self.assertEqual((p["fx"]["crush"], p["fx"]["drive"]), (1, 0))
        self.assertEqual(len(errors), 2)

    def test_partial_echo_gets_defaults(self):
        p, errors = self.load('"fx": {"echo": {"mix": 0.5}}')
        self.assertEqual(errors, [])
        self.assertEqual(p["fx"]["echo"]["time_ms"], 250)

    def test_midi_channel_and_notes_are_checked(self):
        p, errors = self.load('"midi": {"channel": 40, "pad_notes": [1, 2], "knob_cc": [1, 2, 300]}')
        self.assertEqual(p["midi"]["channel"], 16)
        self.assertEqual(p["midi"]["pad_notes"], list(range(36, 52)))
        self.assertEqual(p["midi"]["knob_cc"], [1, 2, 91])     # only the bad one goes back to its default
        self.assertEqual(len(errors), 3)


class MicTests(unittest.TestCase):
    def test_file_names_are_safe(self):
        from box import mic
        self.assertEqual(mic.clean_name("my_clap_2"), "my_clap_2")
        for bad in ("", "../x", "a b", "Big", "x" * 30, None, 5):
            self.assertIsNone(mic.clean_name(bad), repr(bad))

    def test_wav_header_is_44_bytes_and_says_how_long(self):
        import struct
        from box import mic
        head = mic.wav_header(100)
        self.assertEqual(len(head), 44)
        self.assertEqual(head[:4], b"RIFF")
        self.assertEqual(struct.unpack("<I", head[40:44])[0], 200)
        self.assertEqual(struct.unpack("<I", head[24:28])[0], 16000)

    def test_clip_is_centred_and_levelled(self):
        from box import mic
        raw = [32768 + (1000 if i % 2 else -1000) for i in range(100)]
        clip = mic.to_clip(raw)
        self.assertEqual(max(clip), int(0.9 * 32767))
        self.assertLess(abs(sum(clip)), 100)

    def test_a_silent_recording_makes_no_clip(self):
        from box import mic
        self.assertIsNone(mic.clip_bytes([32768] * 50))
        self.assertIsNone(mic.clip_bytes([]))

    def test_finished_file_is_header_plus_two_bytes_per_sample(self):
        from box import mic
        data = mic.clip_bytes([32768 + (5000 if i % 2 else -5000) for i in range(40)])
        self.assertEqual(len(data), 44 + 80)


class DemoLockTests(unittest.TestCase):
    def test_lock_defaults_off_and_only_true_turns_it_on(self):
        p, _ = P.load('{"sounds": {"a": {}}, "pads": ["a"]}')
        self.assertFalse(p["demo_lock"])
        p, _ = P.load('{"sounds": {"a": {}}, "pads": ["a"], "demo_lock": "yes"}')
        self.assertFalse(p["demo_lock"])
        p, _ = P.load('{"sounds": {"a": {}}, "pads": ["a"], "demo_lock": true}')
        self.assertTrue(p["demo_lock"])

    def test_locked_box_ignores_mode_keys_but_plays_pads_and_play(self):
        c = Controls()
        c.locked = True
        self.assertEqual(c.key_down("STEP", 0), [("locked", "STEP")])
        self.assertEqual(c.key_down("SHIFT", 0), [("locked", "SHIFT")])
        self.assertIsNone(c.mode)
        self.assertEqual(c.key_down("PLAY", 0), [("transport",)])
        self.assertEqual(c.pad_down(0, ["a"] + [None] * 15, 0), [("play_pad", 0)])

    def test_locked_live_key_does_not_record(self):
        c = Controls()
        c.key_down("LIVE", 0)
        c.locked = True                                   # locking drops LIVE
        self.assertFalse(c.live)
        self.assertEqual(c.pad_down(0, ["a"] + [None] * 15, 0), [("play_pad", 0)])


class ProjectTests(unittest.TestCase):
    def test_starter_project_is_clean(self):
        p, errors = P.load(starter_text())
        self.assertEqual(errors, [])
        self.assertEqual(len(p["pads"]), 16)
        self.assertTrue(all(name in p["sounds"] for name in p["pads"]))
        self.assertEqual(p["beat"]["patterns"][0]["kick"], "x...x...x..x....")

    def test_bad_json_falls_back_to_something_playable(self):
        p, errors = P.load("{not json")
        self.assertTrue(errors)
        self.assertIn("beep", p["sounds"])

    def test_out_of_range_values_are_clamped_and_reported(self):
        p, errors = P.load('{"sounds": {"a": {"pitch": 99999, "volume": 3}}, "pads": ["a"], "beat": {"tempo": 400}}')
        self.assertEqual(p["sounds"]["a"]["pitch"], 12000)
        self.assertEqual(p["sounds"]["a"]["volume"], 1)
        self.assertEqual(p["beat"]["tempo"], P.TEMPO_MAX)
        self.assertEqual(len(errors), 3)

    def test_unknown_pad_sound_is_dropped(self):
        p, errors = P.load('{"sounds": {"a": {}}, "pads": ["a", "nope"]}')
        self.assertIsNone(p["pads"][1])
        self.assertTrue(any("nope" in e for e in errors))

    def test_patterns_are_normalised(self):
        p, _ = P.load('{"sounds": {"a": {}}, "beat": {"patterns": [{"a": "x1X"}]}}')
        self.assertEqual(p["beat"]["patterns"][0]["a"], "xxx" + "." * 13)

    def test_set_path(self):
        p, _ = P.load(starter_text())
        self.assertIsNone(P.set_path(p, "sounds.kick.decay_ms", 500))
        self.assertEqual(p["sounds"]["kick"]["decay_ms"], 500)
        self.assertIsNone(P.set_path(p, "pads.0", "snare"))
        self.assertIn("no such", P.set_path(p, "sounds.kick.decayy", 1))
        self.assertIn("no such", P.set_path(p, "sounds.nope.pitch", 1))


class BeatTests(unittest.TestCase):
    def make(self, tempo=120, swing=0.0):
        b = Beat()
        b.load({"tempo": tempo, "swing": swing, "current": 0, "chain": [],
                "patterns": [{"kick": "x...x...x...x...", "hat": "xxxxxxxxxxxxxxxx"}]})
        return b

    # Times are whole ms, like clock.py on the box.
    def test_step_length(self):
        self.assertAlmostEqual(self.make().step_ms(), 125)

    def test_ticks_play_steps_on_time(self):
        b = self.make()
        b.play(now=0)
        self.assertEqual(b.tick(0), [(0, ["kick", "hat"])])
        self.assertEqual(b.tick(100), [])
        self.assertEqual(b.tick(125), [(1, ["hat"])])

    def test_stall_does_not_burst(self):
        b = self.make()
        b.play(now=0)
        b.tick(0)
        self.assertLessEqual(len(b.tick(10000)), 2)
        self.assertEqual(b.tick(10010), [])

    def test_swing_delays_the_offbeat(self):
        b = self.make(swing=0.2)
        b.play(now=0)
        b.tick(0)
        self.assertEqual(b.tick(125), [])              # step 1 is late
        self.assertEqual(len(b.tick(150)), 1)          # 125 * 1.2
        self.assertEqual(b.tick(249), [])
        self.assertEqual(len(b.tick(250)), 1)          # step 2 back on the grid

    def step_times(self, b, start, steps):
        """Tick 1 ms at a time and return the time each step fired."""
        times, t = [], start
        while len(times) < steps:
            if b.tick(t):
                times.append(t)
            t += 1
        return times

    def test_uneven_tempo_does_not_drift(self):
        # 180 BPM: a 16th is 83.33 ms, which isn't a whole number. Three steps must still land on exactly 250 ms,
        # and 48 steps (one minute's worth of beats is 720) on exactly 4000 ms.
        b = self.make(tempo=180)
        b.play(now=0)
        times = self.step_times(b, 0, 49)
        self.assertEqual(times[3], 250)
        self.assertEqual(times[48], 4000)
        self.assertTrue(all(83 <= b2 - a <= 84 for a, b2 in zip(times, times[1:])))

    def test_timing_is_exact_after_days_switched_on(self):
        # The reason the clock is ints: 10 days after power-on, steps are still exactly 125 ms apart.
        start = 10 * 24 * 3600 * 1000
        b = self.make()
        b.play(now=start)
        times = self.step_times(b, start, 33)
        self.assertEqual({b2 - a for a, b2 in zip(times, times[1:])}, {125})

    def test_tempo_is_clamped(self):
        b = self.make()
        b.tempo += 500
        self.assertEqual(b.tempo, 180)
        b.tempo = 1
        self.assertEqual(b.tempo, 60)

    def test_chain_moves_each_bar(self):
        b = self.make()
        b.patterns.append({"kick": "." * 16})
        b.chain = [0, 1]
        b.play(now=0)
        t = 0
        b.tick(t)
        self.assertEqual(b.current, 0)
        for _ in range(16):
            t += 125
            b.tick(t)
        self.assertEqual(b.current, 1)

    def test_editing(self):
        b = self.make()
        b.toggle("snare", 4)
        self.assertTrue(b.is_on("snare", 4))
        b.clear()
        self.assertEqual(b.sounds_at(0), [])
        b.select(3)
        self.assertEqual(len(b.patterns), 4)
        b.next_pattern()
        self.assertEqual(b.current, 0)


class ControlsTests(unittest.TestCase):
    pads = ["kick", "snare"] + [None] * 14

    def test_plain_pad_plays(self):
        self.assertEqual(Controls().pad_down(0, self.pads, 0), [("play_pad", 0)])

    def test_sound_mode_selects_then_exits(self):
        c = Controls()
        c.key_down("SOUND", 0)
        acts = c.pad_down(1, self.pads, 0)
        self.assertIn(("select", 1), acts)
        self.assertIn(("play_pad", 1), acts)
        self.assertEqual(c.mode, "SOUND")                 # tap in: the mode stays until you tap it again
        self.assertEqual(c.selected_pad, 1)

    def test_step_mode_toggles_steps_of_selected_sound(self):
        c = Controls()
        c.key_down("STEP", 0)
        c.key_up("STEP", 100)                              # a tap
        self.assertEqual(c.pad_down(5, self.pads, 200), [("toggle_step", "kick", 5)])
        c.key_down("STEP", 300)
        c.key_up("STEP", 400)                              # tap again: out
        self.assertIsNone(c.mode)

    def test_mute_toggles(self):
        c = Controls()
        c.key_down("MUTE", 0)
        self.assertEqual(c.pad_down(1, self.pads, 0), [("mute", "snare", True)])
        self.assertEqual(c.pad_down(1, self.pads, 0), [("mute", "snare", False)])

    def test_tap_tempo(self):
        c = Controls()
        c.key_down("TEMPO", 0)
        acts = []
        for i in range(4):
            acts = c.pad_down(0, self.pads, i * 500)       # a tap every 500 ms = 120 BPM
        self.assertIn(("tempo", 120), acts)

    def test_live_records(self):
        c = Controls()
        c.key_down("LIVE", 0)
        self.assertIn(("record", "kick", 0), c.pad_down(0, self.pads, 0))    # the sound, and the pad (for a roll)


EXAMPLES = os.path.join(ROOT, "examples")


class ExampleTests(unittest.TestCase):
    """Each starting-point my_box.py must load and run its hooks without hardware."""

    def run_example(self, name):
        hooks.reset()
        sys.modules.pop("example_" + name, None)
        import importlib.util
        spec = importlib.util.spec_from_file_location("example_" + name, os.path.join(EXAMPLES, name + ".py"))
        spec.loader.exec_module(importlib.util.module_from_spec(spec))
        hooks.fire_start()
        for n in range(16):
            hooks.fire_pad(n)
            hooks.fire_release(n)
        hooks.fire_key("PLAY")
        hooks.run_timers(1000)
        hooks.run_timers(2000)
        self.assertEqual(hooks.errors, [])

    def test_every_example_runs(self):
        names = sorted(f[:-3] for f in os.listdir(EXAMPLES) if f.endswith(".py"))
        self.assertEqual(names, ["addon_mod", "effects_box", "melodic_synth", "midi_controller", "pocket_synth",
                                 "rhythm_game", "toolkit"])
        for name in names:
            with self.subTest(example=name):
                self.run_example(name)

    def test_every_example_has_its_own_project_file(self):
        """The app loads both files together. test_starting_points.py runs each pair on the pretend box."""
        for name in sorted(f[:-3] for f in os.listdir(EXAMPLES) if f.endswith(".py")):
            with self.subTest(example=name):
                with open(os.path.join(EXAMPLES, name + "_project.json")) as f:
                    p, errors = P.load(f.read())
                self.assertEqual(errors, [])
                self.assertEqual(p["personality"], name)

    def test_examples_only_import_box(self):
        fallback = [os.path.join("fallback", f) for f in os.listdir(os.path.join(EXAMPLES, "fallback"))]
        for f in [f for f in os.listdir(EXAMPLES) if f != "fallback"] + fallback:
            if not os.path.isfile(os.path.join(EXAMPLES, f)):
                continue
            with open(os.path.join(EXAMPLES, f)) as handle:
                text = handle.read()
            for line in text.splitlines():
                if line.startswith("import ") or line.startswith("from "):
                    self.assertIn(line.split()[1], ("box", "math", "random"), f)


class HookTests(unittest.TestCase):
    def setUp(self):
        hooks.reset()

    def test_crash_is_caught_reported_and_paused(self):
        calls = []

        @box.on_pad
        def bad(n):
            calls.append(n)
            raise ValueError("boom")

        hooks.fire_pad(3)
        hooks.fire_pad(4)
        self.assertEqual(calls, [3])                    # paused after the first crash
        self.assertEqual(len(hooks.errors), 1)
        name, line, text = hooks.errors[0]
        self.assertEqual(name, "bad")
        self.assertIn("boom", text)

    def test_error_line(self):
        tb = 'Traceback:\n  File "code.py", line 3\n  File "my_box.py", line 12, in faster\nAttributeError: x'
        self.assertEqual(hooks.error_line(tb), 12)

    def test_timers(self):
        ticks = []

        @box.every(0.1)
        def t():
            ticks.append(1)

        for i in range(11):
            hooks.run_timers(i * 100)            # the engine passes whole ms; every(0.1) means every 100 ms
        self.assertEqual(len(ticks), 11)

    def test_bad_swipe_direction(self):
        with self.assertRaises(ValueError):
            box.on_swipe("sideways")

    def test_starter_my_box_imports_without_hardware(self):
        sys.modules.pop("my_box", None)
        import my_box  # noqa: F401
        self.assertIn("pad_hit", hooks.summary())
        before = box.beat.current
        hooks.fire_pad(15)
        self.assertEqual(hooks.errors, [])
        self.assertEqual(box.beat.current, before)      # only one pattern: next wraps to itself


class LinkTests(unittest.TestCase):
    def test_round_trip_and_noise(self):
        d = LineDecoder()
        text = "hello from print()\r\n" + encode({"ev": "pad", "n": 3}) + "\r\n" + encode({"cmd": "x"})[:8]
        self.assertEqual(d.feed(text), [{"ev": "pad", "n": 3}])
        self.assertEqual(d.feed(encode({"cmd": "x"})[8:] + "\n"), [{"cmd": "x"}])

    def test_bad_json_is_counted_not_raised(self):
        d = LineDecoder()
        self.assertEqual(d.feed("@313 {oops\n"), [])
        self.assertEqual(d.bad, 1)


class MappingTests(unittest.TestCase):
    def test_resolve(self):
        self.assertEqual(mapping.resolve("selected.tone_hz", "kick"), "sounds.kick.tone_hz")
        self.assertIsNone(mapping.resolve("selected.tone_hz", None))
        self.assertEqual(mapping.resolve("fx.echo.mix", "kick"), "fx.echo.mix")
        self.assertIsNone(mapping.resolve("sounds.kick.wave", "kick"))     # not drivable
        self.assertIsNone(mapping.resolve("none", "kick"))

    def test_tilt_pitch(self):
        spec = {"min": -12, "max": 12}
        self.assertAlmostEqual(mapping.tilt_value(1.0, spec, base=110), 220)
        self.assertAlmostEqual(mapping.tilt_value(0.0, spec, base=110), 110)


if __name__ == "__main__":
    unittest.main()


class BeatPendingTests(unittest.TestCase):
    """pending() lets the engine skip tick() on the many passes where no step is due (tick makes garbage)."""

    def beat(self):
        from box.sequencer import Beat
        b = Beat()
        b.load({"tempo": 120, "swing": 0, "current": 0, "chain": [], "patterns": [{"kick": "x..............."}]})
        return b

    def test_not_pending_while_stopped(self):
        self.assertFalse(self.beat().pending(1000))

    def test_pending_as_soon_as_it_starts_then_only_when_a_step_is_due(self):
        b = self.beat()
        b.play(1000)
        self.assertTrue(b.pending(1000))             # the first step plays at once
        self.assertEqual(len(b.tick(1000)), 1)
        self.assertFalse(b.pending(1001))
        self.assertFalse(b.pending(1124))
        self.assertTrue(b.pending(1125))             # 16th notes at 120 BPM are 125 ms apart

    def test_pending_right_after_play_with_no_time(self):
        b = self.beat()
        b.play()                                     # how team code starts the beat: box.beat.play()
        self.assertTrue(b.pending(5))
        self.assertEqual([step for step, _ in b.tick(5)], [0])

    def test_pending_after_stop_and_play(self):
        b = self.beat()
        b.play(0); b.tick(0); b.stop()
        self.assertFalse(b.pending(500))
        b.play(700)
        self.assertTrue(b.pending(700))

    def test_pending_through_a_stall_and_a_resync(self):
        b = self.beat()
        b.play(0); b.tick(0)
        self.assertTrue(b.pending(1000))             # eight steps behind
        self.assertEqual(len(b.tick(1000)), 2)       # two late steps, then it resyncs
        self.assertFalse(b.pending(1001))

    def test_pending_with_no_steps_left_still_lets_tick_resync(self):
        b = self.beat()
        b.play(0); b.tick(0)
        self.assertTrue(b.pending(400))
        self.assertEqual(b.tick(400, 0), [])
        self.assertFalse(b.pending(401))

    def test_a_gated_beat_plays_the_same_as_an_ungated_one(self):
        for tempo, swing in ((133, 0.5), (180, 0.3), (61, 0.0)):
            gated, plain = self.beat(), self.beat()
            for b in (gated, plain):
                b.tempo = tempo; b.swing = swing; b.play(0)
            for now in range(0, 4000):
                if now == 1500:
                    gated.tempo = plain.tempo = 170
                heard = gated.tick(now) if gated.pending(now) else []
                self.assertEqual(heard, plain.tick(now), (tempo, swing, now))

    def test_pending_agrees_with_tick_on_every_millisecond(self):
        b = self.beat()
        b.play(0)
        for now in range(0, 1000):
            pending = b.pending(now)
            self.assertEqual(pending, bool(b.tick(now)), now)
