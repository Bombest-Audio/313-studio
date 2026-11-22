"""A chain plays patterns in order, one bar each, round and round: how a beat becomes a song.
On the box: hold PATTERN and tap two or more pattern pads. Picking one pattern on its own turns the chain off
(docs/box-ux.md A3).
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
from box.sequencer import Beat  # noqa: E402

STEP_MS = 125                    # 120 BPM
BAR_MS = 16 * STEP_MS


def beat_with(patterns):
    b = Beat()
    for _ in range(patterns - 1):
        b.patterns.append({})
    return b


def bars(b, count, now=0):
    """Play `count` bars from `now`. Returns the pattern that was current at step 1 of each bar."""
    seen = []
    for _ in range(count * 16):
        b.tick(now)
        if b.step == 0:
            seen.append(b.current)
        now += STEP_MS
    return seen


class BeatChain(unittest.TestCase):
    def test_a_chain_plays_its_patterns_in_order_one_bar_each_and_starts_again(self):
        b = beat_with(3)
        b.set_chain([2, 0, 0, 1])
        b.play(0)
        self.assertEqual(bars(b, 6), [2, 0, 0, 1, 2, 0])

    def test_stopped_the_first_pattern_of_a_new_chain_shows_at_once(self):
        b = beat_with(3)
        b.set_chain([2, 1])
        self.assertEqual(b.current, 2)
        self.assertEqual(b.chain, [2, 1])

    def test_a_chain_made_in_the_middle_of_a_bar_starts_from_its_first_pattern_at_the_next_bar(self):
        b = beat_with(3)
        b.play(0)
        first = bars(b, 2)                         # two bars of pattern 0, no chain yet
        b.tick(2 * BAR_MS)                         # into bar 3
        b.tick(2 * BAR_MS + STEP_MS)
        b.set_chain([1, 2])
        self.assertEqual(b.current, 0)             # the bar that is playing is not cut short
        self.assertEqual(first, [0, 0])
        self.assertEqual(bars(b, 3, 2 * BAR_MS + 2 * STEP_MS)[:2], [1, 2])

    def test_the_bar_that_is_playing_counts_when_it_is_the_chains_first_pattern(self):
        """Pattern 1 is playing and you chain 1 then 2: the next bar is 2, not 1 over again."""
        b = beat_with(3)
        b.play(0)
        b.tick(0)
        b.tick(STEP_MS)
        b.set_chain([0, 1])
        self.assertEqual(bars(b, 3, 2 * STEP_MS), [1, 0, 1])

    def test_a_chain_set_between_play_and_the_first_step_still_starts_with_its_first_pattern(self):
        """PLAY has been pressed but no step has sounded yet: no bar of pattern 1 has been heard to count."""
        b = beat_with(3)
        b.play(0)
        b.set_chain([0, 1])
        self.assertEqual(bars(b, 3), [0, 1, 0])

    def test_making_a_playing_chain_longer_does_not_send_it_back_to_the_start(self):
        """Holding PATTERN and tapping a third pad sets the chain again. The bars already played still count."""
        b = beat_with(3)
        b.set_chain([0, 1])
        b.play(0)
        self.assertEqual(bars(b, 2), [0, 1])       # the second bar is playing
        b.set_chain([0, 1, 2])
        self.assertEqual(bars(b, 3, 2 * BAR_MS), [2, 0, 1])

    def test_setting_the_same_chain_again_changes_nothing(self):
        b = beat_with(3)
        b.set_chain([0, 1, 2])
        b.play(0)
        self.assertEqual(bars(b, 2), [0, 1])
        b.set_chain([0, 1, 2])
        self.assertEqual(bars(b, 2, 2 * BAR_MS), [2, 0])

    def test_a_chain_that_only_starts_the_same_is_a_different_chain(self):
        """[1, 2, 3] is playing its second bar and is replaced by [1, 2, 4]: that is a new chain, from the top."""
        b = beat_with(4)
        b.set_chain([0, 1, 2])
        b.play(0)
        self.assertEqual(bars(b, 2), [0, 1])
        b.set_chain([0, 1, 3])
        self.assertEqual(bars(b, 3, 2 * BAR_MS), [0, 1, 3])

    def test_a_different_chain_starts_from_its_own_first_pattern(self):
        b = beat_with(3)
        b.set_chain([0, 1])
        b.play(0)
        self.assertEqual(bars(b, 2), [0, 1])
        b.set_chain([2, 0])
        self.assertEqual(bars(b, 2, 2 * BAR_MS), [2, 0])

    def test_patterns_that_do_not_exist_are_left_out_of_a_chain(self):
        b = beat_with(2)
        b.set_chain([0, 7, 1, -1])
        self.assertEqual(b.chain, [0, 1])

    def test_an_empty_chain_is_no_chain_and_the_pattern_stays(self):
        b = beat_with(3)
        b.set_chain([2, 1])
        b.set_chain([])
        self.assertEqual(b.chain, [])
        self.assertEqual(b.current, 2)

    def test_picking_one_pattern_turns_the_chain_off(self):
        for pick in (lambda b: b.select(1), lambda b: b.next_pattern(), lambda b: b.prev_pattern(),
                     lambda b: b.queue(1)):
            with self.subTest(pick=pick):
                b = beat_with(3)
                b.set_chain([2, 0])
                pick(b)
                self.assertEqual(b.chain, [])

    def test_a_pattern_queued_while_a_chain_plays_ends_the_chain_and_arrives_at_the_bar(self):
        b = beat_with(3)
        b.set_chain([2, 0])
        b.play(0)
        b.tick(0)
        b.tick(STEP_MS)
        b.queue(1)
        self.assertEqual(b.chain, [])
        self.assertEqual(bars(b, 2, 2 * STEP_MS)[-1], 1)

    def test_undo_drops_chain_entries_for_patterns_that_are_gone(self):
        b = beat_with(2)
        snap = b.snapshot()
        b.add_empty()                              # pattern 2
        b.set_chain([0, 2, 1])
        b.restore(snap)                            # pattern 2 is gone again
        self.assertEqual(b.chain, [0, 1])
        b.play(0)
        self.assertEqual(bars(b, 3), [0, 1, 0])    # and it plays without reaching for a missing pattern

    def test_undo_in_the_middle_of_a_chain_does_not_repeat_or_skip_a_bar(self):
        b = beat_with(3)
        b.set_chain([0, 1, 2])
        b.play(0)
        self.assertEqual(bars(b, 2), [0, 1])       # the second bar (pattern 1) is playing
        b.restore(b.snapshot())                    # an undo that leaves every pattern in place
        self.assertEqual(bars(b, 2, 2 * BAR_MS), [2, 0])

    def test_the_chain_is_saved_with_the_beat(self):
        b = beat_with(3)
        b.set_chain([2, 1])
        self.assertEqual(b.dump()["chain"], [2, 1])


class NextBar(unittest.TestCase):
    """Which pattern plays when the bar ends: the beat knows before it gets there."""

    def test_with_no_chain_and_nothing_queued_it_is_the_same_pattern(self):
        b = beat_with(3)
        b.play(0)
        b.tick(0)
        self.assertEqual(b.next_bar_pattern(), 0)

    def test_a_queued_pattern_is_next(self):
        b = beat_with(3)
        b.play(0)
        b.tick(0)
        b.queue(2)
        self.assertEqual(b.next_bar_pattern(), 2)

    def test_a_chain_says_its_next_pattern_and_wraps(self):
        b = beat_with(3)
        b.set_chain([0, 1, 2])
        b.play(0)
        seen = []
        for bar in range(4):
            bars(b, 1, bar * BAR_MS)                # play one whole bar
            seen.append((b.current, b.next_bar_pattern()))
        self.assertEqual(seen, [(0, 1), (1, 2), (2, 0), (0, 1)])

    def test_a_chain_set_while_another_pattern_plays_starts_with_its_first(self):
        b = beat_with(3)
        b.play(0)
        b.tick(0)
        b.set_chain([1, 2])
        self.assertEqual(b.next_bar_pattern(), 1)


class BoxChain(BoxCase):
    """The same rules through the real keys and pads, on the pretend box."""

    def setUp(self):
        super().setUp()
        self.beat = self.engine.beat
        self.beat.add_empty()
        self.beat.add_empty()
        self.beat.select(0)                        # three patterns, the first one showing

    def hold_pattern_and_tap(self, *pads):
        self.down("PATTERN")
        for n in pads:
            self.pad(n)
        self.up("PATTERN")

    def said(self):
        """The message on the screen right now (a takeover, else the note line), or None."""
        now = self.box.now_ms()
        toast = self.engine.toasts.current(now)
        return toast[0] if toast else (self.engine.toasts.note_text(now) or None)

    def test_hold_pattern_and_tap_two_pads_makes_a_chain(self):
        self.hold_pattern_and_tap(2, 0)
        self.assertEqual(self.beat.chain, [2, 0])
        self.assertEqual(self.said(), "CHN 2")

    def test_the_same_pattern_can_be_in_a_chain_more_than_once(self):
        self.hold_pattern_and_tap(0, 0, 1)
        self.assertEqual(self.beat.chain, [0, 0, 1])

    def test_one_pad_in_a_hold_is_a_plain_pick_and_turns_a_chain_off(self):
        self.beat.set_chain([0, 1])
        self.hold_pattern_and_tap(2)
        self.assertEqual(self.beat.chain, [])
        self.assertEqual(self.beat.current, 2)
        self.assertEqual(self.said(), "NO CHN")

    def test_a_plain_pick_with_no_chain_says_nothing(self):
        self.hold_pattern_and_tap(2)
        self.assertIsNone(self.said())

    def test_taps_with_pattern_latched_never_make_a_chain(self):
        self.key("PATTERN")                        # a tap: the mode stays on
        self.pad(1)
        self.pad(2)
        self.assertEqual(self.beat.chain, [])
        self.assertEqual(self.beat.current, 2)

    def test_each_hold_starts_a_new_chain(self):
        self.hold_pattern_and_tap(0, 1)
        self.hold_pattern_and_tap(2, 1)
        self.assertEqual(self.beat.chain, [2, 1])

    def test_the_new_pattern_pad_is_not_part_of_a_chain(self):
        self.hold_pattern_and_tap(0, 3)            # pad 4 is the "new pattern" pad when there are three
        self.assertEqual(len(self.beat.patterns), 4)
        self.assertEqual(self.beat.chain, [])
        self.assertEqual(self.beat.current, 3)

    def test_a_chain_is_at_most_16_bars(self):
        self.hold_pattern_and_tap(*([0, 1] * 10))
        self.assertEqual(len(self.beat.chain), 16)

    def test_the_chain_plays_in_order_and_the_playing_bar_is_not_cut(self):
        self.key("PLAY")
        self.box.run(0.3)                          # pattern 1 is playing
        self.hold_pattern_and_tap(1, 2)
        self.assertEqual(self.beat.current, 0)     # still the bar that was playing
        seen = []
        for _ in range(4):                         # a bar is 2 s at 120 BPM
            self.box.run(2.0)
            seen.append(self.beat.current)
        self.assertEqual(seen, [1, 2, 1, 2])

    def test_a_bar_that_ends_between_the_first_and_second_pad_is_not_played_twice(self):
        """Slow fingers: the first pad's pattern has already started when the second pad lands."""
        self.key("PLAY")
        self.box.run(0.3)
        self.down("PATTERN")
        self.pad(1)                                # pattern 2 is queued for the end of the bar
        self.box.run(2.0)                          # the bar ends: pattern 2 is playing
        self.assertEqual(self.beat.current, 1)
        self.pad(2)                                # now the chain is 2 then 3
        self.up("PATTERN")
        seen = []
        for _ in range(3):
            self.box.run(2.0)
            seen.append(self.beat.current)
        self.assertEqual(seen, [2, 1, 2])          # straight on to pattern 3, not pattern 2 again

    def test_a_pick_while_a_chain_plays_sticks(self):
        """Before, a pad pressed while a chain ran did not stick: the chain took the next bar anyway."""
        self.hold_pattern_and_tap(0, 1)
        self.key("PLAY")
        self.box.run(0.3)
        self.hold_pattern_and_tap(2)
        self.box.run(2.0)
        self.assertEqual(self.beat.current, 2)
        self.box.run(2.0)
        self.assertEqual(self.beat.current, 2)

    def hit_the_kick_just_before_the_bar_ends(self):
        """With LIVE already held, press pad 1 about 100 ms into step 16 (a step is 125 ms): nearer to the downbeat
        than to step 16, and the bar has not ended yet."""
        self.down("LIVE")
        while self.beat.step != 15:
            self.box.run(0.01)
        self.box.run(0.09)
        self.hw.press_pad(0)
        self.box.run(0.01)
        self.assertEqual(self.beat.step, 15)        # still the old bar when the hit was handled

    def test_a_live_hit_just_before_the_bar_ends_lands_in_the_pattern_that_plays_next(self):
        """A hit a moment before the downbeat belongs to step 1 of the bar that is about to start. With a chain
        that bar is another pattern, so that is where the hit must go."""
        self.beat.patterns[0] = {}                  # the starter beat has a kick on step 1: start from empty
        self.beat.set_chain([0, 1])
        self.key("PLAY")
        self.hit_the_kick_just_before_the_bar_ends()
        self.assertEqual(self.beat.patterns[1].get("kick", "." * 16)[0], "x")
        self.assertEqual(self.beat.patterns[0].get("kick", "." * 16)[0], ".")

    def test_the_same_with_a_queued_pattern(self):
        self.beat.patterns[0] = {}
        self.key("PLAY")
        self.box.run(0.2)
        self.beat.queue(2)
        self.hit_the_kick_just_before_the_bar_ends()
        self.assertEqual(self.beat.patterns[2].get("kick", "." * 16)[0], "x")
        self.assertEqual(self.beat.patterns[0].get("kick", "." * 16)[0], ".")

    def test_with_one_pattern_looping_an_early_hit_stays_in_it(self):
        self.beat.patterns[0] = {}
        self.key("PLAY")
        self.hit_the_kick_just_before_the_bar_ends()
        self.assertEqual(self.beat.patterns[0]["kick"][0], "x")

    def kick_on_step_1(self, pattern):
        return self.beat.patterns[pattern].get("kick", "." * 16)[0] == "x"

    def test_the_pattern_is_chosen_when_the_pad_is_hit(self):
        """The rule: the hit goes into the pattern that was coming up when it was played, and stays there. It is in
        the beat at once, so a save, a stop or an undo a moment later all see it. (From the box nobody can change
        what comes next in those few ms: with LIVE held, pads record.)"""
        self.beat.patterns[0] = {}
        self.key("PLAY")
        self.box.run(0.2)
        self.beat.queue(1)
        self.hit_the_kick_just_before_the_bar_ends()
        self.beat.queue(2)                          # the app changes what comes next, still before the downbeat
        self.box.run(0.06)
        self.assertEqual(self.beat.current, 2)
        self.assertTrue(self.kick_on_step_1(1))
        self.assertFalse(self.kick_on_step_1(2))

    def test_an_early_hit_is_heard_once(self):
        self.beat.patterns[0] = {}
        self.key("PLAY")
        self.hit_the_kick_just_before_the_bar_ends()
        played = len(self.hw.played)
        self.box.run(0.1)                           # past the downbeat: the step it was recorded on comes round
        self.assertEqual(len(self.hw.played), played)

    def test_if_another_pattern_starts_after_all_its_own_step_1_still_plays(self):
        """The early kick went into pattern 2, then the app queued pattern 3, which has a kick on step 1 of its own.
        Only the step the hit was recorded on is skipped: pattern 3's kick is a different note and must sound."""
        self.beat.patterns[0] = {}
        self.beat.patterns[2] = {"kick": "x..............."}
        self.key("PLAY")
        self.box.run(0.2)
        self.beat.queue(1)
        self.hit_the_kick_just_before_the_bar_ends()
        self.beat.queue(2)
        played = len(self.hw.played)
        self.box.run(0.06)                          # past the downbeat
        self.assertEqual(self.beat.current, 2)
        self.assertEqual(len(self.hw.played), played + 1)

    def test_an_early_hit_is_part_of_the_take_and_its_undo(self):
        self.beat.patterns[0] = {}
        self.key("PLAY")
        self.hit_the_kick_just_before_the_bar_ends()
        self.box.run(0.06)
        self.hw.release_pad(0)
        self.up("LIVE")
        self.assertEqual(self.said(), "+1 HITS")
        self.down("SHIFT")
        self.key("LIVE")
        self.assertFalse(self.kick_on_step_1(0))

    def test_a_save_before_the_downbeat_includes_the_hit(self):
        import json
        self.beat.patterns[0] = {}
        self.beat.set_chain([0, 1])
        self.key("PLAY")
        self.hit_the_kick_just_before_the_bar_ends()
        self.engine.save()
        saved = json.loads(self.box.read_disk("project.json"))
        self.assertEqual(saved["beat"]["patterns"][1].get("kick", "." * 16)[0], "x")

    def test_a_stop_before_the_downbeat_keeps_the_hit_where_a_save_put_it(self):
        self.beat.patterns[0] = {}
        self.key("PLAY")
        self.box.run(0.2)
        self.beat.queue(1)
        self.hit_the_kick_just_before_the_bar_ends()
        saved = self.engine.snapshot()
        self.beat.stop()
        self.box.run(0.2)
        self.assertEqual(self.engine.snapshot()["beat"]["patterns"], saved["beat"]["patterns"])
        self.assertTrue(self.kick_on_step_1(1))

    def test_an_undo_then_a_redo_before_the_downbeat_brings_the_hit_back(self):
        """Undo and redo each move one whole step: the take with its hit, or the beat before it."""
        self.beat.patterns[0] = {}
        self.key("PLAY")
        self.hit_the_kick_just_before_the_bar_ends()
        played = len(self.hw.played)
        t = self.box.now_ms()                       # LIVE up, undo: all before the downbeat
        self.hw._events = [("pad", 0, False, t), ("key", "LIVE", False, t + 1), ("key", "SHIFT", True, t + 2),
                           ("key", "LIVE", True, t + 3), ("key", "LIVE", False, t + 4)]
        self.box.run(0.005)
        self.assertFalse(self.kick_on_step_1(0))    # undone
        t = self.box.now_ms()
        self.hw._events = [("key", "LIVE", True, t), ("key", "LIVE", False, t + 1), ("key", "SHIFT", False, t + 2)]
        self.box.run(0.2)
        self.assertTrue(self.kick_on_step_1(0))     # redone
        self.assertEqual(len(self.hw.played), played)   # and not played a second time on the downbeat

    def test_a_clear_right_after_the_hit_clears_the_hit_too(self):
        """The hit came first, so SHIFT + STEP wipes it with the rest of the row, and undo brings it back."""
        self.beat.patterns[0] = {"kick": "....x..........."}
        self.key("PLAY")
        self.hit_the_kick_just_before_the_bar_ends()
        t = self.box.now_ms()
        self.hw._events = [("pad", 0, False, t), ("key", "LIVE", False, t + 1), ("key", "SHIFT", True, t + 2),
                           ("key", "STEP", True, t + 3), ("key", "STEP", False, t + 4)]
        self.box.run(0.2)
        self.assertNotIn("x", self.beat.patterns[0].get("kick", ""))
        self.key("LIVE")                            # SHIFT is still down: undo the clear
        self.assertEqual(self.beat.patterns[0]["kick"], "x...x...........")

    def test_the_screen_is_told_the_chain_counting_from_1(self):
        self.hold_pattern_and_tap(1, 2)
        self.assertEqual(self.engine._view_state(self.box.now_ms())["chain"], [2, 3])

    def test_the_app_sets_a_chain_the_same_way(self):
        self.box.send(set="beat.chain", v=[1, 2])
        self.assertEqual(self.beat.chain, [1, 2])
        self.assertEqual(self.beat.current, 1)

    def test_the_chain_is_saved(self):
        self.hold_pattern_and_tap(1, 2)
        self.assertEqual(self.engine.snapshot()["beat"]["chain"], [1, 2])


if __name__ == "__main__":
    unittest.main()
