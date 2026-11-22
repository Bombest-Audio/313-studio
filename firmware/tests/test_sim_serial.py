"""The pretend box's serial port: live link text and the raw REPL that the app saves files with."""
import base64
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sim.serial import CTRL_A, CTRL_B, CTRL_C, CTRL_D, SimSerial  # noqa: E402
from sim.simbox import SimBox  # noqa: E402
from box.link import encode  # noqa: E402


class SerialTestCase(unittest.TestCase):
    def setUp(self):
        self.box = SimBox()
        self.addCleanup(self.box.close)
        self.port = SimSerial(self.box)

    def messages(self, text):
        return [line for line in text.split("\r\n") if line.startswith("@313 ")]

    def enter_raw(self):
        self.port.read()
        self.port.write(CTRL_C + CTRL_C)
        self.assertIn("Press any key", self.port.read())
        self.port.write("\r")
        self.assertIn(">>>", self.port.read())
        self.port.write(CTRL_A)
        self.assertIn("raw REPL; CTRL-B to exit", self.port.read())

    def run_raw(self, code):
        self.port.write(code + CTRL_D)
        return self.port.read()


class LiveTextTests(SerialTestCase):
    def test_first_thing_out_is_the_hello_line(self):
        self.assertIn('"hello"', self.messages(self.port.read())[0])

    def test_commands_in_and_replies_out_as_tagged_lines(self):
        self.port.read()
        self.port.write(encode({"set": "beat.tempo", "v": 140}) + "\n")
        self.port.tick(0.05)
        out = self.port.read()
        self.assertIn('"ack": "beat.tempo"', out)
        self.assertEqual(self.box.engine.beat.tempo, 140)

    def test_a_command_split_across_two_writes_still_works(self):
        self.port.read()
        line = encode({"cmd": "play", "sound": "kick"}) + "\n"
        self.port.write(line[:10])
        self.port.write(line[10:])
        self.port.tick(0.05)
        self.assertEqual(len(self.box.hw.played), 1)


class RawReplTests(SerialTestCase):
    def test_a_known_script_gets_the_ok_frame(self):
        self.enter_raw()
        self.assertEqual(self.run_raw("import os, binascii"), "OK\x04\x04>")

    def test_anything_else_is_refused_and_never_run(self):
        self.enter_raw()
        out = self.run_raw('__import__("os").system("touch /tmp/sim-was-here")')
        self.assertIn("only runs the app's save scripts", out)
        self.assertFalse(os.path.exists("/tmp/sim-was-here"))

    def test_paths_cannot_leave_the_pretend_disk(self):
        self.enter_raw()
        self.run_raw("import os, binascii")
        out = self.run_raw('_f = open("/../escape.txt", "wb")')
        self.assertIn("outside the box disk", out)
        self.assertFalse(os.path.exists(os.path.join(self.box.root, "..", "escape.txt")))

    def test_the_engine_is_paused_while_the_repl_is_open(self):
        self.port.read()
        self.port.write(CTRL_C + CTRL_C)
        before = self.box.now
        self.port.tick(1.0)
        self.assertEqual(self.box.now, before)

    def test_saving_a_file_the_way_the_app_does_it(self):
        self.enter_raw()
        self.run_raw('import os, binascii\n_f = open("/my_box.py.tmp", "wb")')
        self.run_raw('_f.write(binascii.a2b_base64("aW1wb3J0IGJveAo="))')
        out = self.run_raw('_f.close()\n_n = os.stat("/my_box.py.tmp")[6]\nassert _n == 11, "size mismatch %d" % _n\n'
                           'try:\n    os.remove("/my_box.py")\nexcept OSError:\n    pass\n'
                           'os.rename("/my_box.py.tmp", "/my_box.py")\nprint("saved", _n)')
        self.assertIn("saved 11", out)
        self.assertEqual(self.box.read_disk("my_box.py"), b"import box\n")
        self.assertFalse(os.path.exists(os.path.join(self.box.root, "my_box.py.tmp")))

    def test_a_wrong_size_is_caught_and_the_old_file_is_left_alone(self):
        before = self.box.read_disk("my_box.py")
        self.enter_raw()
        self.run_raw('import os, binascii\n_f = open("/my_box.py.tmp", "wb")')
        out = self.run_raw('_f.close()\n_n = os.stat("/my_box.py.tmp")[6]\nassert _n == 99, "size mismatch %d" % _n')
        self.assertIn("size mismatch", out)
        self.assertEqual(self.box.read_disk("my_box.py"), before)

    def test_new_folder_is_made_and_an_existing_one_is_not_an_error(self):
        self.enter_raw()
        make = 'import os, binascii\ntry:\n    os.mkdir("/sounds")\nexcept OSError:\n    pass'
        self.assertEqual(self.run_raw(make), "OK\x04\x04>")
        self.assertEqual(self.run_raw(make), "OK\x04\x04>")
        self.assertTrue(os.path.isdir(os.path.join(self.box.root, "sounds")))

    def test_leave_and_reboot_restarts_the_engine_with_the_saved_files(self):
        code = base64.b64encode(b"import box\n@box.on_pad\ndef h(n):\n    box.beat.tempo = 99\n").decode()
        self.enter_raw()
        self.run_raw('import os, binascii\n_f = open("/my_box.py", "wb")')
        self.run_raw('_f.write(binascii.a2b_base64("%s"))\n_f.close()' % code)
        self.port.write(CTRL_B)
        self.port.read()
        self.port.write(CTRL_D)
        out = self.port.read()
        self.assertIn("soft reboot", out)
        self.assertIn('"hello"', out)
        self.box.hw.press_pad(0)
        self.port.tick(0.05)
        self.assertEqual(self.box.engine.beat.tempo, 99)


if __name__ == "__main__":
    unittest.main()


class HandTests(SerialTestCase):
    def hand(self, **action):
        self.port.write(encode({"hand": action}) + "\n")
        self.port.tick(0.05)
        return self.messages(self.port.read())

    def test_pressing_a_pad_sends_pad_events_like_the_real_box(self):
        self.port.read()
        down = self.hand(pad=3, on=True)
        up = self.hand(pad=3, on=False)
        self.assertIn('"ev": "pad"', down[0])
        self.assertIn('"on": true', down[0])
        self.assertIn('"on": false', up[0])

    def test_pressing_a_key_sends_a_key_event(self):
        self.port.read()
        self.assertTrue(any('"name": "PLAY"' in m for m in self.hand(key="PLAY", on=True)))

    def test_turning_a_knob_changes_what_the_engine_reads(self):
        self.hand(knob=1, v=0.8)
        self.assertEqual(self.box.hw.knob(1), 0.8)

    def test_knob_values_are_kept_between_0_and_1(self):
        self.hand(knob=0, v=9)
        self.assertEqual(self.box.hw.knob(0), 1.0)

    def test_nonsense_is_ignored(self):
        self.port.read()
        for bad in ({"pad": 99, "on": True}, {"key": "NOPE", "on": True}, {"knob": 5, "v": 1}, {"knob": 0, "v": "loud"}):
            self.assertEqual([m for m in self.hand(**bad) if '"screen"' not in m], [])
        self.assertEqual(self.box.hw.knob(0), 0.5)


class ScreenTests(SerialTestCase):
    """The engine sends its screen once the app watches (docs/live-link.md). The pretend box adds nothing of its own."""

    def screens(self, text):
        import json
        return [json.loads(m[len("@313 "):])["screen"] for m in self.messages(text) if '"screen"' in m]

    def watch(self):
        self.port.write('@313 {"cmd": "watch", "on": true}\n')

    def test_no_screen_until_the_app_watches(self):
        self.port.tick(0.5)
        self.assertEqual(self.screens(self.port.read()), [])

    def test_once_watched_it_shows_the_home_grid(self):
        self.watch()
        self.port.tick(0.5)
        shown = self.screens(self.port.read())[-1]
        self.assertEqual(shown["view"]["label"][0], "")         # home has no label
        self.assertEqual(shown["view"]["grid"][0], "M")        # pad 1 holds the picked sound
        self.assertIsNone(shown["view"]["take"])
        self.assertIsNone(shown["splash"])

    def test_it_is_sent_again_only_when_it_changes(self):
        self.watch()
        self.port.tick(0.5)
        self.port.read()
        self.port.tick(0.3)
        self.assertEqual(self.screens(self.port.read()), [])

    def test_a_key_press_sends_the_new_screen(self):
        self.watch()
        self.port.tick(0.5)
        self.port.read()
        self.port.write('@313 {"hand": {"key": "TEMPO", "on": true}}\n')
        self.port.tick(0.3)
        self.assertEqual(self.screens(self.port.read())[-1]["view"]["label"][0], "120BPM")   # TEMPO held shows the tempo