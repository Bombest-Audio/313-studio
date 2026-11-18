"""The boot animation as a phase of the engine's main loop: it plays by the clock, never blocks, ends on a press,
and holds back the beat, the boot text and the team's on_start until it is over."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from sim.simbox import SimBox  # noqa: E402
from box import bootanim  # noqa: E402

START_CODE = "import box\n\n@box.on_start\ndef hello():\n    box.screen.text('TEAM', 5)\n"


class BootTests(unittest.TestCase):
    def tearDown(self):
        self.box.close()

    def shown(self):
        """The message in the big line's slot right now, or an empty string."""
        return (self.box.engine.toasts.current(self.box.now_ms()) or ("", 0))[0]

    def test_plays_frames_by_the_clock_then_hands_over(self):
        self.box = SimBox(boot=True)
        self.assertTrue(self.box.engine.boot.playing)
        self.box.run(0.52)
        self.assertEqual(self.box.display.snapshot()["splash"], 10)      # 520 ms in, 50 ms a frame
        frames = self.box.display.splash_frames
        self.assertEqual(frames, sorted(set(frames)), "frames only go forward and none shows twice")
        self.box.run(1.0)
        self.assertEqual(self.box.display.snapshot()["splash"], 29)      # held on the last frame
        self.box.run(1.0)                                                # 2.5 s: past the rule drop and the glitch
        self.assertFalse(self.box.engine.boot.playing)
        self.assertIsNone(self.box.display.snapshot()["splash"])
        self.assertTrue(bootanim.finished(2500, False))

    def test_a_late_tick_skips_frames_instead_of_showing_old_ones(self):
        self.box = SimBox(boot=True)
        self.box.now = 0.62
        self.box.engine.tick(self.box.now_ms())
        self.assertEqual(self.box.display.splash_frames, [12])

    def test_on_start_and_boot_text_wait_for_the_end(self):
        self.box = SimBox(my_box_text=START_CODE, boot=True)
        self.box.run(1.0)
        self.assertEqual(self.shown(), "")                  # nothing queued yet
        self.box.run(1.6)
        self.assertEqual(self.shown(), "TEAM")              # on_start text goes up when the boot ends

    def test_beat_stays_stopped_during_the_boot(self):
        self.box = SimBox(boot=True)
        self.box.run(0.5)
        self.assertFalse(self.box.engine.beat.playing)

    def test_a_pad_press_skips_the_boot_and_is_still_handled(self):
        self.box = SimBox(my_box_text=START_CODE, boot=True)
        self.box.run(0.3)
        self.box.hw.press_pad(3)
        self.box.run(0.02)
        self.assertFalse(self.box.engine.boot.playing)
        self.assertIsNone(self.box.display.snapshot()["splash"])
        self.assertIn({"ev": "pad", "n": 3, "on": True}, self.box.link.sent)
        self.assertEqual(self.shown(), "TEAM")

    def test_a_key_press_skips_the_boot_too(self):
        self.box = SimBox(boot=True)
        self.box.run(0.3)
        self.box.hw.press_key("PLAY")
        self.box.run(0.02)
        self.assertFalse(self.box.engine.boot.playing)

    def test_link_commands_are_answered_during_the_boot(self):
        self.box = SimBox(boot=True)
        self.box.send(cmd="hello")
        self.assertTrue(self.box.link.messages("hello"))
        self.assertTrue(self.box.engine.boot.playing)

    def test_missing_file_means_no_boot(self):
        self.box = SimBox(my_box_text=START_CODE)
        self.assertFalse(self.box.engine.boot.playing)
        self.assertEqual(self.shown(), "TEAM")

    def test_bad_file_means_no_boot(self):
        self.box = SimBox()
        with open(os.path.join(self.box.root, "splash.bin"), "wb") as f:
            f.write(b"not a splash file")
        self.box.reboot()
        self.assertFalse(self.box.engine.boot.playing)
        self.assertIsNone(self.box.display.snapshot()["splash"])

    def test_reboot_plays_the_boot_again(self):
        self.box = SimBox(boot=True)
        self.box.run(2.5)
        self.assertFalse(self.box.engine.boot.playing)
        self.box.reboot()
        self.assertTrue(self.box.engine.boot.playing)


if __name__ == "__main__":
    unittest.main()
