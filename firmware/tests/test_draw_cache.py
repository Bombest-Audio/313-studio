"""The screen draw reuses results it already worked out (each one cost ~1 ms on the box). A reused result must never be a stale one."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box import mapping, view  # noqa: E402


class Memos(unittest.TestCase):
    def test_kline_gives_the_same_line_every_time_and_stays_small(self):
        first = view.kline("TONE", "2400HZ", "<")
        self.assertEqual(first, view.kline("TONE", "2400HZ", "<"))
        self.assertEqual(len(first), view.LINE_COLS)
        for i in range(view.CACHE_MAX * 3):
            view.kline("TONE", "%dHZ" % i, "")
        self.assertLessEqual(len(view._KLINES), view.CACHE_MAX)
        self.assertEqual(first, view.kline("TONE", "2400HZ", "<"))

    def test_knob_parts_keeps_each_answer_apart_and_stays_small(self):
        self.assertEqual(mapping.knob_parts("beat.tempo", 120), ("BPM", "120"))
        self.assertEqual(mapping.knob_parts("beat.tempo", 90), ("BPM", "90"))
        self.assertEqual(mapping.knob_parts("sounds.kick.tone_hz", 0), ("TONE", "OFF"))
        self.assertEqual(mapping.knob_parts("sounds.kick.tone_hz", 2400), ("TONE", "2400HZ"))
        for i in range(mapping.PARTS_MEMO_MAX * 3):
            mapping.knob_parts("beat.tempo", 60 + i % 100 + i / 1000)
        self.assertLessEqual(len(mapping._PARTS_MEMO), mapping.PARTS_MEMO_MAX)
        self.assertEqual(mapping.knob_parts("beat.tempo", 120), ("BPM", "120"))


class Fresh(BoxCase):
    def test_the_path_of_a_selected_target_follows_the_selected_sound(self):
        settings = self.engine.settings
        self.c.selected_pad = 0
        first = settings.path("selected.pitch")
        self.c.selected_pad = 5
        second = settings.path("selected.pitch")
        self.assertNotEqual(first, second)
        self.assertEqual(second, "sounds.%s.pitch" % self.engine.selected_sound())
        self.assertIsNone(settings.path(["not", "text"]))

    def test_the_strip_follows_every_step_change_and_each_pattern(self):
        engine = self.engine
        sound = engine.selected_sound()
        steps = engine._steps_of(sound)
        before = list(steps)
        engine.beat.set_step(sound, 3, not before[3])
        self.assertEqual(engine._steps_of(sound)[3], not before[3])
        self.assertEqual(engine._steps_of(None), (False,) * 16)
        engine.beat.patterns.append({})                    # box.beat is shared with later tests: put it back as it was
        try:
            engine.beat.select(len(engine.beat.patterns) - 1)
            self.assertEqual(list(engine._steps_of(sound)), [False] * 16)
        finally:
            engine.beat.select(0)
            engine.beat.patterns.pop()
        self.assertEqual(engine._steps_of(sound)[3], not before[3])


if __name__ == "__main__":
    unittest.main()
