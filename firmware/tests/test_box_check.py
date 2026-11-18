"""firmware/tools/box_check.py runs a list of checks on a real box (tools/box_check_steps.py is the list). The same
list must pass on the pretend box, so the checker itself is checked before anyone trusts it on hardware.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from sim.simbox import SimBox  # noqa: E402
import box_check_steps  # noqa: E402


class BoxCheckOnThePretendBox(unittest.TestCase):
    def setUp(self):
        self.box = SimBox()
        self.addCleanup(self.box.close)
        self.box.run(1.7)

    def go(self, ms, each=None):
        """Run the pretend box for ms of its own time, calling each() after every pass."""
        for _ in range(int(ms // 10)):
            self.box.run(0.01)
            if each:
                each()

    def test_every_check_passes(self):
        results = box_check_steps.run(self.box.engine, self.go)
        failed = [r for r in results if not r[0]]
        self.assertEqual(failed, [])
        self.assertGreaterEqual(len(results), 20)

    def test_a_check_that_is_wrong_is_reported_as_failed(self):
        """A checker that can't fail proves nothing: break the roll and its checks must say so."""
        self.box.engine.roll.due = lambda when, already: []
        results = box_check_steps.run(self.box.engine, self.go)
        failed = [name for ok, name, got, want in results if not ok]
        self.assertTrue(any("roll" in name for name in failed), failed)

    def test_midi_that_does_not_go_out_fails_the_midi_checks(self):
        """The checks count a MIDI message only if the hardware took it. A box whose USB MIDI is not being listened
        to must not pass them."""
        def nobody_listening(status, a, b, channel=1):
            raise OSError("the computer is not taking MIDI")
        self.box.hw.midi_send = nobody_listening
        results = box_check_steps.run(self.box.engine, self.go)
        failed = [name for ok, name, got, want in results if not ok]
        self.assertEqual(sorted(failed), ["MIDI: a pad sends its note on and note off",
                                          "MIDI: each knob sends its controller number"])


class FakeSerial:
    def __init__(self):
        self.written = []

    def write(self, data):
        self.written.append(data)


class LeavingTheBox(unittest.TestCase):
    def test_the_box_is_stopped_before_it_is_restarted(self):
        """If a check hangs, the program on the box is still running when the tool gives up. A restart is only
        obeyed at the REPL, so the tool must stop the program first (Ctrl-C), or the box is left stuck."""
        import box_check
        box = FakeSerial()
        box_check.restart(box, pause=0)
        sent = b"".join(box.written)
        self.assertTrue(sent.startswith(box_check.CTRL_C), sent)
        self.assertTrue(sent.endswith(box_check.CTRL_D), sent)
        self.assertLess(sent.index(box_check.CTRL_C), sent.index(box_check.CTRL_D))


if __name__ == "__main__":
    unittest.main()
