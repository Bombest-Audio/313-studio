"""A setting name the box does not have, like box.sounds["kick"].cutoff = 800 or box.beat.bpm = 140, must stop the hook
with an error on that line, not be stored on the object and do nothing. AI-written code guesses names like these.
On a computer (the pretend box) __slots__ does it. CircuitPython ignores __slots__, so a real box is unchanged.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402

WRONG = (
    ('box.sounds["kick"].cutoff = 800', "cutoff"),
    ('box.sounds["kick"].release = 0.5', "release"),
    ("box.beat.bpm = 140", "bpm"),
    ('box.music.root = "C"', "root"),
    ("box.screen.brightness = 1", "brightness"),
    ("box.pads.count = 8", "count"),
    ("box.knobs.four = 1", "four"),
    ("box.midi.channel = 2", "channel"),
    ("box.motion.sensitivity = 2", "sensitivity"),
    ("box.hand.range = 2", "range"),
    ("box.sounds.default = 1", "default"),
    ("box.addons.touch = 1", "touch"),
)


class UnknownNames(BoxCase):
    def test_a_name_that_is_not_a_setting_is_refused(self):
        for line, name in WRONG:
            with self.subTest(line=line):
                with self.assertRaises(AttributeError) as caught:
                    exec(line, {"box": box})
                self.assertIn(name, str(caught.exception))
        self.assertEqual(box.beat.tempo, 120)

    def test_real_settings_still_work(self):
        kick = box.sounds["kick"]
        kick.pitch = 60
        kick.decay = 0.2
        box.beat.tempo = 100
        box.beat.swing = 0.2
        box.music.key = "C major"
        self.assertEqual(self.engine.project["sounds"]["kick"]["pitch"], 60)
        self.assertEqual(box.beat.tempo, 100)
        self.assertEqual(box.music.key, "C major")


HOOK = """import box


@box.on_pad
def hit(n):
    box.sounds["kick"].cutoff = 800
"""


class InAHook(BoxCase):
    MY_BOX = HOOK

    def test_the_error_names_the_students_line(self):
        self.pad(0)
        errors = self.box.link.messages("err")
        self.assertEqual(len(errors), 1)
        self.assertEqual(errors[0]["err"]["line"], 6)
        self.assertIn("cutoff", errors[0]["err"]["text"])


if __name__ == "__main__":
    unittest.main()
