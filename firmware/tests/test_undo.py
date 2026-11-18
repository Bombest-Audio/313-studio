"""Undo and redo: SHIFT + LIVE swaps one snapshot of the patterns (docs/box-ux.md A3).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402


class UndoTests(BoxCase):
    def undo(self):
        self.down("SHIFT")
        self.key("LIVE")
        self.up("SHIFT")

    def test_nothing_to_undo(self):
        self.undo()
        self.assertEqual(self.big(), "NO UNDO")

    def test_undo_clear_sound_and_redo(self):
        self.assertTrue(self.engine.beat.is_on("kick", 0))
        self.down("SHIFT")
        self.key("STEP")
        self.up("SHIFT")
        self.assertFalse(self.engine.beat.is_on("kick", 0))
        self.undo()
        self.assertTrue(self.engine.beat.is_on("kick", 0))
        self.assertEqual(self.big(), "UNDO")
        self.undo()                                            # again = redo
        self.assertFalse(self.engine.beat.is_on("kick", 0))
        self.assertEqual(self.big(), "REDO")
        self.undo()
        self.assertTrue(self.engine.beat.is_on("kick", 0))

    def test_undo_copy(self):
        self.down("SHIFT")
        self.key("PATTERN")
        self.up("SHIFT")
        self.assertEqual(len(self.engine.beat.patterns), 2)
        self.undo()
        self.assertEqual(len(self.engine.beat.patterns), 1)
        self.assertEqual(self.engine.beat.current, 0)

    def test_undo_new_pattern_pad(self):
        self.key("PATTERN")
        self.pad(1)
        self.assertEqual(len(self.engine.beat.patterns), 2)
        self.undo()
        self.assertEqual(len(self.engine.beat.patterns), 1)

    def test_undo_live_take(self):
        self.engine.beat.play(self.box.now_ms())
        self.box.run(0.05)
        before = [dict(p) for p in self.engine.beat.patterns]
        self.down("LIVE")
        self.pad(4)                                            # clap, recorded on the nearest step
        self.pad(5)
        self.up("LIVE")
        self.assertIn("clap", self.engine.beat.pattern())
        self.assertEqual(self.big(), "+2 HITS")
        self.undo()
        self.assertEqual(self.engine.beat.patterns, before)

    def test_a_take_with_no_hits_leaves_undo_alone(self):
        self.down("SHIFT")
        self.key("STEP")
        self.up("SHIFT")
        self.engine.beat.play(self.box.now_ms())
        self.box.run(0.05)
        self.down("LIVE")
        self.up("LIVE")
        self.engine.beat.stop()
        self.undo()                                            # still undoes the clear
        self.assertTrue(self.engine.beat.is_on("kick", 0))

    def test_undo_shake_randomize_and_clear(self):
        self.box.send(**{"set": "moves.shake", "v": "randomize"})
        before = [dict(p) for p in self.engine.beat.patterns]
        self.hw.shake()
        self.box.run(0.05)
        self.assertNotEqual(self.engine.beat.patterns, before)
        self.assertEqual(self.big(), "NEW BEAT")
        self.undo()
        self.assertEqual(self.engine.beat.patterns, before)
        self.box.send(**{"set": "moves.shake", "v": "clear"})
        self.hw.shake()
        self.box.run(0.05)
        self.assertEqual(self.engine.beat.pattern(), {})
        self.undo()
        self.assertEqual(self.engine.beat.patterns, before)

    def test_a_new_edit_ends_the_redo(self):
        self.down("SHIFT")
        self.key("STEP")
        self.up("SHIFT")
        self.undo()                                            # kick is back; the next press would redo
        self.down("SHIFT")
        self.key("PATTERN")                                    # a new undoable edit
        self.up("SHIFT")
        self.undo()
        self.assertEqual(self.big(), "UNDO")                   # undo, not redo
        self.assertEqual(len(self.engine.beat.patterns), 1)

    def test_step_taps_are_not_undoable(self):
        self.key("STEP")
        self.pad(7)
        self.undo()
        self.assertEqual(self.big(), "NO UNDO")
        self.assertTrue(self.engine.beat.is_on("kick", 7))


if __name__ == "__main__":
    unittest.main()
