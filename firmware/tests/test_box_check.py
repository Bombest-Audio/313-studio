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
    """Stands in for the serial port. `answers` is what the box "says" back, one piece per read."""

    def __init__(self, answers=()):
        self.written = []
        self.answers = list(answers)

    def write(self, data):
        self.written.append(data)

    def read(self, size):
        return self.answers.pop(0) if self.answers else b""

    def reset_input_buffer(self):
        pass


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

    def test_a_box_that_never_gives_its_repl_is_still_restarted(self):
        """The tool stops the box's program before it knows whether the REPL will answer. If it does not, the box
        must not be left stopped."""
        import box_check
        box = FakeSerial()                         # says nothing back
        with self.assertRaises(SystemExit):
            box_check.check(box, "steps", pause=0)
        sent = b"".join(box.written)
        self.assertTrue(sent.endswith(box_check.CTRL_D), sent)

    def test_results_come_back_from_a_box_that_answers(self):
        import box_check
        box = FakeSerial([b"raw REPL; CTRL-B to exit", b"OK", b"RESULT PASS | a check | 1 | 1\r\nDONE 1\r\n"])
        printed = box_check.check(box, "steps", pause=0)
        self.assertIn("RESULT PASS | a check", printed)
        self.assertTrue(b"".join(box.written).endswith(box_check.CTRL_D))


class TheHandsCheckTalks(unittest.TestCase):
    """With --hands the box asks for one press at a time. The person has to see each ask as it comes, not at the end."""

    def test_each_ask_is_passed_on_as_it_arrives(self):
        import box_check
        heard = []
        box = FakeSerial([b"raw REPL; CTRL-B to exit", b"OK",
                          b"ASK PAD 1\r\n", b"ASK KEY SOU", b"ND\r\nRESULT PASS | pad 1 | 'pad 1' | 'pad 1'\r\n",
                          b"DONE 1\r\n"])
        printed = box_check.check(box, "steps", pause=0, on_line=heard.append)
        self.assertEqual([line for line in heard if line.startswith("ASK")], ["ASK PAD 1", "ASK KEY SOUND"])
        self.assertIn("DONE 1", printed)

    def test_the_first_line_is_read_even_though_the_box_puts_ok_in_front_of_it(self):
        """The raw REPL answers "OK" and then the program's output, with no line break between. A board with every
        part fitted prints nothing before its first result, so that result comes glued to the OK."""
        import box_check
        box = FakeSerial([b"raw REPL; CTRL-B to exit", b"OKRESULT PASS | first | 1 | 1\r\nDONE 1\r\n"])
        printed = box_check.check(box, "steps", pause=0)
        self.assertEqual(box_check.read_results(printed), [("PASS", "first", "1", "1")])

    def test_an_ask_becomes_a_sentence_for_the_person(self):
        import box_check
        self.assertEqual(box_check.for_the_person("ASK PAD 7"), "Press pad 7: second row, third from the left")
        self.assertEqual(box_check.for_the_person("ASK KEY PLAY"), "Press the PLAY key")
        self.assertIsNone(box_check.for_the_person("RESULT PASS | pad 1 | 'pad 1' | 'pad 1'"))

    def test_the_port_and_the_mode_are_read_from_the_command_line(self):
        import box_check
        self.assertEqual(box_check.arguments(["--hands", "/dev/cu.usbmodem1201"]), (True, "/dev/cu.usbmodem1201"))
        self.assertEqual(box_check.arguments(["/dev/cu.usbmodem1201"]), (False, "/dev/cu.usbmodem1201"))
        self.assertEqual(box_check.arguments(["--hands"]), (True, None))
        self.assertEqual(box_check.arguments([]), (False, None))


class ReadingTheResults(unittest.TestCase):
    """The box prints one line per check and then how many there were. The tool only trusts a run it saw all of."""

    GOOD = "RESULT PASS | first | 1 | 1\r\nRESULT FAIL | second | 2 | 3\r\nDONE 2\r\n"

    def test_a_whole_run_is_read(self):
        import box_check
        results = box_check.read_results(self.GOOD)
        self.assertEqual(results, [("PASS", "first", "1", "1"), ("FAIL", "second", "2", "3")])

    def test_a_run_with_a_line_missing_is_not_trusted(self):
        """Serial text can lose a line. A pass must mean every check was seen to pass."""
        import box_check
        with self.assertRaises(ValueError):
            box_check.read_results(self.GOOD.replace("RESULT PASS | first | 1 | 1\r\n", ""))

    def test_a_run_that_never_finished_is_not_trusted(self):
        import box_check
        with self.assertRaises(ValueError):
            box_check.read_results("RESULT PASS | first | 1 | 1\r\n")

    def test_the_same_check_twice_is_not_trusted(self):
        import box_check
        with self.assertRaises(ValueError):
            box_check.read_results("RESULT PASS | first | 1 | 1\r\nRESULT PASS | first | 1 | 1\r\nDONE 2\r\n")


class FindingTheBox(unittest.TestCase):
    """The tool stops and restarts whatever it talks to, so it only picks a port by itself when the device there
    says it is a 313 Box (boot.py gives the box that USB name)."""

    BOX = ("/dev/cu.usbmodem1201", "313 Box")
    OTHER = ("/dev/cu.usbmodem1301", "Pico W")

    def test_the_one_313_box_is_found(self):
        import box_check
        self.assertEqual(box_check.pick_port([self.OTHER, self.BOX]), "/dev/cu.usbmodem1201")

    def test_another_board_on_its_own_is_never_taken_for_the_box(self):
        import box_check
        with self.assertRaises(SystemExit):
            box_check.pick_port([self.OTHER])

    def test_two_boxes_means_the_tool_asks_which(self):
        import box_check
        with self.assertRaises(SystemExit):
            box_check.pick_port([self.BOX, ("/dev/cu.usbmodem1401", "313 Box")])

    def test_no_device_is_an_error(self):
        import box_check
        with self.assertRaises(SystemExit):
            box_check.pick_port([])


if __name__ == "__main__":
    unittest.main()
