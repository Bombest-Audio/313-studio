"""The code on the Lab's build-idea pages (app/public/lessons) runs on the pretend box and does what the page says.
Each block is a <pre data-run="..."> that teams copy into my_box.py, so this test reads the page itself.
Run: python3 -m unittest discover -s firmware/tests -v"""
import html
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import ROOT  # noqa: E402
from sim.simbox import SimBox  # noqa: E402
from box import hooks  # noqa: E402

LESSONS = os.path.join(ROOT, "..", "app", "public", "lessons")


def blocks(page):
    with open(os.path.join(LESSONS, page)) as f:
        text = f.read()
    return {m.group(1): html.unescape(m.group(2)) for m in re.finditer(r'<pre id="\w+" data-run="(\w+)">(.*?)</pre>', text, re.S)}


CODE = dict(blocks("rhythm-game.html"), **blocks("music-theory.html"))


class LabCodeTest(unittest.TestCase):
    def boot(self, name):
        box = SimBox(my_box_text=CODE[name])
        self.addCleanup(box.close)
        box.run(1.7)                        # past the boot text
        return box

    def shown(self, box):
        cur = box.engine.toasts.current(box.now_ms())
        return cur[0] if cur else ""

    def tap(self, box, n):
        box.hw.press_pad(n)
        box.run(0.01)
        box.hw.release_pad(n)

    def key(self, box, name):
        box.hw.press_key(name)
        box.run(0.03)
        box.hw.release_key(name)
        box.run(0.03)

    def no_errors(self, box):
        self.assertEqual(hooks.errors + box.link.messages("err"), [])

    def test_every_page_block_is_here(self):
        self.assertEqual(sorted(CODE), ["chords", "progression", "quiz", "rhythm"])

    def test_rhythm_game_judges_each_beat_once_and_shows_the_score(self):
        box = self.boot("rhythm")
        self.key(box, "PLAY")
        said = {}
        for _ in range(300):
            box.run(0.01)
            step = box.engine.beat.step
            if step in (4, 8, 13, 14) and step not in said:
                self.tap(box, 0)
                said[step] = self.shown(box)
        self.assertEqual(said[4], "PERFECT")
        self.assertEqual(said[8], "PERFECT")
        self.assertEqual(said[13], "GOOD")
        self.assertEqual(said[14], "GOOD")              # step 14 is still beat 13's window, so it counts once
        self.key(box, "PLAY")
        self.assertEqual(self.shown(box), "SCORE 5")     # 2 + 2 + 1, and the second hit on beat 13 scored nothing
        self.no_errors(box)

    def test_chord_pads_play_three_notes_and_name_the_chord(self):
        box = self.boot("chords")
        names = []
        for n in range(7):
            before = len(box.hw.played)
            self.tap(box, n)
            box.run(0.03)
            self.assertEqual(len(box.hw.played[before:]), 3, "pad %d" % (n + 1))     # three notes, one chord
            names.append(self.shown(box))
        self.assertEqual(names, ["I MAJ", "II MIN", "III MIN", "IV MAJ", "V MAJ", "VI MIN", "VII DIM"])
        self.no_errors(box)

    def test_progression_plays_one_chord_a_bar(self):
        box = self.boot("progression")
        self.key(box, "PLAY")
        seen = []
        for _ in range(4):
            box.run(0.3)
            seen.append(self.shown(box))
            box.run(box.engine.beat.step_ms() * 16 / 1000 - 0.3)
        self.assertEqual(seen, ["CHORD I", "CHORD V", "CHORD VI", "CHORD IV"])
        self.no_errors(box)

    def test_quiz_asks_then_says_yes_to_the_right_pad(self):
        box = self.boot("quiz")
        self.tap(box, 7)
        box.run(0.8)
        self.assertEqual(self.shown(box), "WHICH ONE?")
        results = []
        for n in range(7):
            self.tap(box, n)
            box.run(0.03)
            results.append(self.shown(box))
            if results[-1].startswith("YES"):
                break
        self.assertIn(n, (3, 4, 5))                      # the quiz only asks IV, V or VI
        self.assertTrue(all(text.startswith("NOT") for text in results[:-1]), results)
        self.no_errors(box)


if __name__ == "__main__":
    unittest.main()
