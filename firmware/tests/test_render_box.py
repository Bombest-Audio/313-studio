"""render_box.py plays a project on the pretend box and mixes what synthio would play. The checks that make sound are
skipped where numpy and scipy are missing, since nothing else in the firmware needs them.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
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
