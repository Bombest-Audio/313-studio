"""render_box.py plays a project on the pretend box and mixes what synthio would play. The checks that make sound are
skipped where numpy and scipy are missing, since nothing else in the firmware needs them.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import json
import math
import sys
import tempfile
import unittest
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402

sys.path.insert(0, os.path.join(ROOT, "tools"))

try:
    import render_box
except ImportError:
    render_box = None


def starter(name):
    with open(os.path.join(ROOT, "CIRCUITPY", name)) as f:
        return f.read()


@unittest.skipUnless(render_box, "needs numpy and scipy")
class RenderBoxTest(unittest.TestCase):
    def test_moves(self):
        self.assertEqual(render_box.read_moves("# a comment\ntap 13 0.4\nrepeat 2\nkey PLAY  # go\nwait 1\nend\n"),
                         [("tap", [13.0, 0.4])] + [("key", ["PLAY"]), ("wait", [1.0])] * 2)

    def test_a_wrong_move_names_its_line(self):
        for text in ("wait 1\njump 3", "wait 1\ntap", "wait 1\nknob 1 0 1", "wait 1\nend"):
            with self.assertRaisesRegex(ValueError, "line 2"):
                render_box.read_moves(text)
        with self.assertRaisesRegex(ValueError, "no end"):
            render_box.read_moves("repeat 2\nwait 1")

    def test_move_ranges_name_the_line(self):
        bad = ("tap 0", "down 17", "up 1.5", "knob 4 0 1 1", "key UNKNOWN", "wait -1",
               "wait nan", "tap 1 inf", "step 0", "step 17", "repeat 0\nwait 1\nend")
        for move in bad:
            with self.subTest(move=move), self.assertRaisesRegex(ValueError, "line 2"):
                render_box.read_moves("wait 0\n" + move)

    def test_step_waits_for_next_visit(self):
        class Beat:
            step = 3

        class Engine:
            beat = Beat()

        class Box:
            engine = Engine()
            hw = None
            ticks = 0

            def run(self, seconds):
                self.ticks += 1
                self.engine.beat.step = (3 + self.ticks // 4) % 16

        box = Box()
        render_box.play(box, [("step", [4.0])])
        self.assertGreaterEqual(box.ticks, 64)

    def test_squeeze_matches_c_scale_above_knee(self):
        for voices in (24, 2):                          # the synth's sum, and the echo's
            scale = (0xfffffff // (32768 * voices - 28000))
            for value in (28001, 40000, voices * 30000, -40000):
                expected = (28000 + ((value - 28000) * scale // 65536) if value > 28000 else
                            -28000 + ((value + 28000) * scale // 65536))
                self.assertAlmostEqual(float(render_box.squeeze(value, voices)), expected, delta=1)

    def test_choke_cuts_a_releasing_hold(self):
        project = json.loads(starter("project.json"))
        project["sounds"]["held"] = {"wave": "sine", "hold": True, "release_ms": 3000, "choke": "g"}
        project["sounds"]["cut"] = {"wave": "sine", "decay_ms": 50, "choke": "g"}
        project["pads"][:2] = ["held", "cut"]
        out = render_box.render(json.dumps(project), "import box\n", "down 1\nwait 0.5\ntap 2\nwait 1")
        audio = out["audio"]
        self.assertGreater(float(abs(audio[int(0.3 * render_box.RATE):int(0.4 * render_box.RATE)]).max()), 100)
        self.assertLess(float(abs(audio[int(1.2 * render_box.RATE):int(1.4 * render_box.RATE)]).max()), 10)

    def test_a_quiet_note_is_let_go_as_fast_as_a_loud_one(self):
        """release_step in synthio/__init__.c does not look at the level, so half way down takes half the time."""
        class Envelope:
            settings = {"attack_time": 1.0, "decay_time": 0.001, "sustain_level": 1.0, "release_time": 0.4}

        note = {"waveform": [32000] * 64, "amplitude": 1.0, "envelope": Envelope}
        entry = {"start": 0, "end": 0.5, "hz": 100, "on": note, "off": note}         # let go half way up the attack
        seconds = len(render_box.note_audio(entry, 3 * render_box.RATE)) / render_box.RATE
        self.assertAlmostEqual(seconds, 0.5 + 0.2, delta=0.03)

    def test_channel_limit_and_send_count(self):
        from sim.simbox import SimBox
        box = SimBox(project_text=starter("project.json"), my_box_text="import box\n")
        try:
            box.run(render_box.BOOT)
            recorder = render_box.Recorder(box)
            box.hw.press_pad(0)
            box.run(0.05)
            self.assertTrue(recorder.notes)
            entry = recorder.notes[0]
            notes = [dict(entry, start=entry["start"] + i * 0.001, send=False) for i in range(26)]
            notes += [dict(entry, start=entry["start"] + i * 0.001, send=True) for i in range(26)]
            problems = []
            accepted = render_box.limit_notes(notes, box.now + 1, problems)
            self.assertEqual((sum(not n["send"] for n in accepted), sum(n["send"] for n in accepted)), (24, 24))
            self.assertEqual(len(problems), 4)
            audio, peak, channels = render_box.mix(accepted, box.now + 1, recorder.effects)
            self.assertEqual(channels, 24)
            self.assertGreater(peak, 30000)                 # the sum itself, not what the limiter made of it
        finally:
            box.close()

    def test_project_error_and_cli_files(self):
        out = render_box.render("not json", "import box\n", "wait 0.1")
        self.assertTrue(any("project.json" in p for p in out["problems"]))
        with tempfile.TemporaryDirectory() as folder:
            code = os.path.join(folder, "my_box.py")
            project = os.path.join(folder, "project.json")
            target = os.path.join(folder, "out.wav")
            with open(code, "w") as f:
                f.write("import box\n")
            with open(project, "w") as f:
                f.write("not json")
            self.assertEqual(render_box.main([project, code, target]), 1)
            self.assertFalse(os.path.exists(target))
            self.assertEqual(render_box.main([project + "-missing", code, target]), 1)
            with open(project, "w") as f:
                f.write(starter("project.json"))
            self.assertEqual(render_box.main([project, code, folder]), 1)

    def test_wav_turns_down_overflow(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "out.wav")
            render_box.write_wav(path, np.array([0.0, 60000.0, -60000.0]))
            with wave.open(path) as f:
                samples = np.frombuffer(f.readframes(3), dtype="<i2")
            self.assertEqual(int(samples[1]), 29000)
            self.assertEqual(int(samples[2]), -29000)

    def test_the_starter_beat_makes_sound_and_is_not_too_loud(self):
        out = render_box.render(starter("project.json"), starter("my_box.py"), "key PLAY\nwait 3\nkey PLAY")
        self.assertEqual(out["problems"], [])
        self.assertGreater(render_box.rms_db(out["audio"]), -30)
        self.assertLess(render_box.db(out["peak"]), 0)
        self.assertLessEqual(out["channels"], render_box.CHANNELS)

    def test_nothing_played_is_silence(self):
        out = render_box.render(starter("project.json"), "import box\n", "wait 0.5")
        self.assertEqual((float(abs(out["audio"]).max()), out["channels"]), (0.0, 0))

    def test_drive_is_louder_and_lofi_drops_the_low_bits(self):
        x = render_box.np.array([100.0, -100.0, 5000.0, 32000.0])
        self.assertEqual(list(render_box.dirty(x, 0, 0)), list(x))
        driven = render_box.dirty(x, 0.5, 0)
        self.assertGreater(driven[0], 200)
        self.assertGreater(driven[2], 5000)
        self.assertLess(driven[3], 32768)
        crushed = render_box.dirty(x, 0, 1)                          # 12 bits go, as mapping.CRUSH_MAX_BITS says
        self.assertEqual(list(crushed % 4096), [0, 0, 0, 0])

    def test_the_echo_comes_back_on_time_and_fades(self):
        echo, block, out = render_box.Echo(), render_box.BLOCK, []
        echo.set_time(100)                                           # 2205 samples
        for i in range(30):
            x = render_box.np.zeros(block)
            x[0] = 8000 if i == 0 else 0
            out += list(echo.block(x, 0.5, 0.5))
        self.assertEqual([(i, v) for i, v in enumerate(out) if v],
                         [(0, 8000), (2205, 8000), (4410, 4000), (6615, 2000)])

    def test_code_can_switch_the_echo_on_part_of_the_way_through(self):
        code = "import box\n@box.on_pad\ndef hit(n):\n    box.effects.set(echo=0.5, repeats=0.9, time=0.2)\n"
        moves = "tap 1\nwait 2"
        dry = render_box.render(starter("project.json"), "import box\n", moves)["audio"]
        wet = render_box.render(starter("project.json"), code, moves)["audio"]
        self.assertGreater(abs(wet[-render_box.RATE:]).max(), 10 * abs(dry[-render_box.RATE:]).max() + 10)

    def test_broken_team_code_is_reported(self):
        out = render_box.render(starter("project.json"), "import box\nnope\n", "wait 0.2")
        self.assertEqual(len(out["problems"]), 1)

    def test_writes_a_wav(self):
        out = render_box.render(starter("project.json"), "import box\n", "tap 1\nwait 0.3")
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "out.wav")
            render_box.write_wav(path, out["audio"])
            with wave.open(path) as f:
                self.assertEqual((f.getnchannels(), f.getframerate(), f.getnframes()),
                                 (1, render_box.RATE, len(out["audio"])))


if __name__ == "__main__":
    unittest.main()
