"""view.py: the View the screen shows (docs/box-ux.md B3 to B8), the cost of sending a change, and the plan."""
import json
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box import pixfont, softscreen, view  # noqa: E402

PADS = ["kick", "snare", None, "hat"] + [None] * 12


def state(**kw):
    s = dict(pads=PADS, sel=0, pattern=1, pattern_count=1, tempo=120, row_hits=[False] * 16)
    s.update(kw)
    return s


def build(**kw):
    return view.build(state(**kw))


class GridTests(unittest.TestCase):
    def test_home_grid_dot_outline_and_muted(self):
        g = build(muted=("snare",))["grid"]
        self.assertEqual(g[:4], "MXBD")
        self.assertEqual(g[4:], "B" * 12)

    def test_hit_is_solid(self):
        self.assertEqual(build(fired=(0, 3))["grid"][:4], "SDBS")

    def test_an_empty_pad_never_lights(self):
        self.assertEqual(build(fired=(2,))["grid"][2], "B")

    def test_live_and_demo_show_the_home_grid(self):
        for kw in ({"live": True}, {"locked": True}):
            self.assertEqual(build(mode="STEP", **kw)["grid"][:4], "MDBD")

    def test_sound_grid(self):
        self.assertEqual(build(mode="SOUND", sel=1)["grid"][:4], "OSBO")

    def test_pattern_grid(self):
        self.assertEqual(build(mode="PATTERN", pattern_count=3, pattern=2)["grid"][:5], "OSOPB")
        self.assertEqual(build(mode="PATTERN", pattern_count=3, pattern=2, chain=[1, 3])["grid"][:5], "SHSPB")
        self.assertEqual(build(mode="PATTERN", pattern_count=3, queued=3, blink=True)["grid"][2], "S")
        self.assertEqual(build(mode="PATTERN", pattern_count=3, queued=3, blink=False)["grid"][2], "O")
        self.assertNotIn("P", build(mode="PATTERN", pattern_count=16)["grid"])

    def test_tempo_grid_counter(self):
        g = build(mode="TEMPO", beat_count=2)["grid"]
        self.assertEqual(g[:4], "SSOO")
        self.assertEqual(g[4:], "B" * 12)

    def test_step_mode_playhead_hole_and_centre(self):
        steps = [True, False] * 8
        g = build(mode="STEP", steps=steps, playing=True, head=0)["grid"]
        self.assertEqual(g[:4], "HOSO")
        g = build(mode="STEP", steps=steps, playing=True, head=1)["grid"]
        self.assertEqual(g[:4], "SCSO")
        self.assertNotIn("H", build(mode="STEP", steps=steps, head=0)["grid"])     # stopped: no playhead

    def test_mute_grid(self):
        self.assertEqual(build(mode="MUTE", muted=("kick",))["grid"][:4], "XOBO")


class LabelTests(unittest.TestCase):
    def test_label_per_mode(self):
        cases = [
            (dict(mode="SOUND"), ["SOUND", "inv"]), (dict(mode="SOUND", held=True), ["SOUND", "plain"]),
            (dict(mode="PATTERN", pattern=2), ["PAT 2", "inv"]), (dict(mode="TEMPO", tempo=120), ["120BPM", "inv"]),
            (dict(mode="STEP"), ["STEP", "inv"]), (dict(mode="MUTE", held=True), ["MUTE", "plain"]),
            (dict(locked=True, mode="SOUND"), ["DEMO", "plain"]), (dict(mic=True), ["MIC", "inv"]),
            (dict(live=True, playing=True), ["REC", "inv"]), (dict(live=True), ["LIVE", "plain"]),
            ({}, ["", "plain"]),
        ]
        for kw, want in cases:
            self.assertEqual(build(**kw)["label"], want, kw)

    def test_labels_fit_six_columns(self):
        self.assertEqual(build(mode="PATTERN", pattern=16)["label"][0], "PAT 16")
        self.assertEqual(build(mode="TEMPO", tempo=180)["label"][0], "180BPM")

    def test_shift_never_changes_the_label(self):
        self.assertEqual(build(mode="STEP", shift=True)["label"], ["STEP", "inv"])
        self.assertTrue(build(mode="STEP", shift=True)["marks"]["shift"])

    def test_hook_mark(self):
        self.assertEqual(build(hook_paused=True)["marks"], {"shift": False, "hook": True})


class RowTests(unittest.TestCase):
    def test_row_flags(self):
        hits = [False] * 16
        hits[0] = hits[4] = True
        row = build(row_hits=hits, head=4, playing=True)["row"]
        self.assertEqual(row[0], view.ON)
        self.assertEqual(row[4], view.ON | view.HEAD)
        self.assertEqual(row[1], 0)
        self.assertFalse(any(f & view.HEAD for f in build(row_hits=hits, head=4)["row"]))


class TakeTests(unittest.TestCase):
    def test_take_knob_with_arrow(self):
        self.assertEqual(build(knob=("TONE", "2400", ">"))["take"],
                         {"label": "TONE", "value": "2400", "arrow": ">", "style": "plain", "bar": None, "glitch": False})

    def test_take_error_inverted_replaces_knob(self):
        take = build(toast=("ERR L12", 3), knob=("TONE", "2400", ""))["take"]
        self.assertEqual((take["style"], take["value"], take["label"]), ("inv", "ERR L12", ""))

    def test_take_save_bar(self):
        take = build(save_bar=0.5, knob=("TONE", "1", ""))["take"]
        self.assertEqual((take["label"], take["bar"], take["value"]), ("SAVE", 0.5, ""))

    def test_a_message_beats_a_knob_and_mic_labels_it(self):
        self.assertEqual(build(toast=("UNDO", 2), knob=("TONE", "1", ""))["take"]["value"], "UNDO")
        self.assertEqual(build(toast=("RECORD 2S", 2), mic=True)["take"]["label"], "MIC")

    def test_saved_glitch(self):
        self.assertTrue(build(toast=("SAVED", 2), glitch=True)["take"]["glitch"])

    def test_text_is_cut_to_ten(self):
        self.assertEqual(build(toast=("A VERY LONG LINE", 2))["take"]["value"], "A VERY LON")


class NoteTests(unittest.TestCase):
    def test_note_cut_to_six(self):
        note = build(note="SNARE_DRUM")["note"]
        self.assertEqual(note, "SNARE ")
        self.assertLessEqual(len(note), view.LABEL_COLS)

    def test_note_is_upper_case(self):
        self.assertEqual(build(note="hat")["note"], "HAT")

    def test_play_view_ignored(self):
        v = build(resting="120 BPM", play_view="bpm")
        self.assertNotIn("120 BPM", json.dumps(v))
        self.assertEqual(v["label"], ["", "plain"])


class ContractTests(unittest.TestCase):
    def test_build_is_json_safe(self):
        v = build(mode="STEP", steps=[True] * 16, playing=True, head=3, shift=True, hook_paused=True,
                  toast=("SAVED", 2), glitch=True, note="kick", chain=[1, 2], knob=("TONE", "1", "<"))
        self.assertEqual(json.loads(json.dumps(v)), v)
        self.assertEqual(sorted(v), ["grid", "label", "marks", "note", "row", "take"])

    def test_every_screen_string_has_glyphs(self):
        for text in ("SOUND", "PAT 16", "180BPM", "STEP", "MUTE", "LIVE", "REC", "DEMO", "MIC", "ERR L12", "COPY>PAT 2",
                     "+6 HITS", "TAP 2", "NEW P4", "NO P9", "CHN 4", "EMPTY", "100%", "-12", "<>!"):
            for ch in text:
                self.assertTrue(ch == " " or pixfont.glyph57(ch) != pixfont.F57_BLANK, (text, ch))


def home(**kw):
    return view.build(state(row_hits=[i % 4 == 0 for i in range(16)], **kw))


class PlanTests(unittest.TestCase):
    def test_cost_matches_spec(self):
        self.assertAlmostEqual(view.cost(12, 2), 0.8 + 0.055 * 24)

    def test_step_tick_fits_budget(self):
        pads = ["kick", "snare", "hat", "clap"] + [None] * 12
        a = view.build(state(pads=pads, playing=True, head=0, fired=(0, 1)))
        b = view.build(state(pads=pads, playing=True, head=1, fired=(2, 3)))
        now, later = view.plan(a, b)
        self.assertLessEqual(sum(ms for _, _, ms in now), view.REFRESH_BUDGET_MS)
        self.assertEqual(later, [])

    def test_all_pads_hitting_drops_fades_first(self):
        pads = ["s%d" % i for i in range(16)]
        a = view.build(state(pads=pads, playing=True, head=0, row_hits=[True] * 16))
        b = view.build(state(pads=pads, playing=True, head=1, row_hits=[True] * 16, fired=tuple(range(16))))
        now, later = view.plan(a, b)
        sent = [k for _, k, _ in now]
        self.assertIn("row.0", sent)
        self.assertIn("row.1", sent)
        self.assertTrue(later)
        self.assertTrue(all(k.startswith("grid.") for _, k, _ in later))

    def test_takeover_in_while_playing_is_seven_one_page_bands(self):
        old = home(playing=True, head=2)
        new = home(playing=True, head=2, knob=("TONE", "1", ""))
        shown, keys = old, []
        for _ in range(12):
            now, _ = view.plan(shown, new)
            if not now:
                break
            self.assertLessEqual(sum(a[2] for a in now), view.REFRESH_BUDGET_MS)
            keys += [k for _, k, _ in now]
            shown = view.merge(shown, new, now)
        self.assertEqual(keys, ["take.%d" % b for b in range(7)])
        self.assertEqual(shown, new)

    def test_takeover_in_while_stopped_is_one_area(self):
        now, later = view.plan(home(), home(knob=("TONE", "1", "")))
        self.assertEqual([k for _, k, _ in now], ["take"])
        self.assertEqual(later, [])

    def test_grid_under_a_takeover_waits_for_it_to_leave(self):
        a = home(knob=("TONE", "1", ""))
        b = home(knob=("TONE", "2", ""), mode="MUTE")
        self.assertEqual([k for _, k, _ in view.areas(a, b)], ["take"])     # the label and grid are covered

    def test_one_big_area_still_sent(self):
        now, later = view.plan(None, home(), budget=0.1)
        self.assertEqual(len(now), 1)
        self.assertTrue(later)

    def test_merge_round_trip(self):
        rnd = random.Random(3)
        for _ in range(20):
            def pick():
                return view.build(state(mode=rnd.choice([None, "SOUND", "STEP", "MUTE", "PATTERN"]),
                                        playing=rnd.random() < 0.5, head=rnd.randrange(16), sel=rnd.randrange(4),
                                        row_hits=[rnd.random() < 0.3 for _ in range(16)],
                                        knob=("TONE", str(rnd.randrange(9)), "") if rnd.random() < 0.3 else None,
                                        shift=rnd.random() < 0.3))
            a, b = pick(), pick()
            shown = a
            for _ in range(60):
                now, _ = view.plan(shown, b)
                if not now:
                    break
                shown = view.merge(shown, b, now)
            if b["take"] is not None:
                continue                         # parts under a takeover wait for it to leave: checked above
            self.assertEqual(shown, b)

    def test_a_busy_step_screen_still_gets_its_takeover(self):
        """STEP with the beat playing changes two tiles and two cells every step: the wipe band must not starve."""
        shown = build(mode="STEP", playing=True, head=0, steps=[True] * 16, row_hits=[False] * 16)
        for head in range(1, 9):
            target = build(mode="STEP", playing=True, head=head, steps=[True] * 16, row_hits=[False] * 16,
                           toast=("ERR L12", 3))
            now, later = view.plan(shown, target)
            self.assertTrue(any(a[1].startswith("take.") for a in now), now)
            shown = view.merge(shown, target, now)
            if view.bands(shown) == view.ALL:
                return
        self.fail("no takeover after 8 steps: %s" % view.bands(shown))

    def test_a_forced_send_is_one_hard_cut_even_while_playing(self):
        old = build(playing=True, head=2)
        new = build(playing=True, head=2, toast=("RECORD 2S", 2), mic=True)
        send = view.areas(old, new, True)
        self.assertIn("take", [a[1] for a in send])
        self.assertEqual(view.bands(view.merge(old, new, send)), view.ALL)

    def test_merge_does_not_change_old(self):
        old = home()
        copy = json.loads(json.dumps(old))
        view.merge(old, home(mode="SOUND"), view.areas(old, home(mode="SOUND")))
        self.assertEqual(old, copy)

    def test_everything_sent_from_blank_gives_the_target(self):
        for v in (home(), home(mode="STEP", shift=True), home(toast=("ERR", 3))):
            self.assertEqual(view.merge(None, v, view.areas(None, v)), v)


class RenderTests(unittest.TestCase):
    """Where things land in the reference picture (softscreen.py). docs/design/box-screens/compare.py checks it
    pixel for pixel against the mock."""

    def lit(self, fb, x, y, w, h):
        return sum(fb[j][i] for j in range(y, y + h) for i in range(x, x + w))

    def test_pad_positions(self):
        self.assertEqual(softscreen.map_xy(0), (37, 42))
        self.assertEqual(softscreen.map_xy(3), (79, 42))
        self.assertEqual(softscreen.map_xy(12), (37, 0))
        self.assertEqual(softscreen.map_xy(15), (79, 0))

    def test_row_cells(self):
        fb = softscreen.render(view.build(state(row_hits=[False, True] + [False] * 14, playing=True, head=0)))
        self.assertEqual(self.lit(fb, 1, 58, 6, 6), 36)          # playhead: solid
        self.assertEqual(self.lit(fb, 9, 58, 6, 6), 20)          # a step with hits: outline
        self.assertEqual(self.lit(fb, 17, 58, 6, 6), 6)          # empty: a line
        self.assertEqual(self.lit(fb, 17, 63, 6, 1), 6)

    def test_takeover_hides_grid_keeps_row(self):
        fb = softscreen.render(view.build(state(row_hits=[True] * 16, knob=("TONE", "1", ""))))
        self.assertEqual(self.lit(fb, 37, 42, 12, 12), 0)
        self.assertEqual(self.lit(fb, 0, 58, 128, 6), 16 * 20)

    def test_inverted_error_band(self):
        fb = softscreen.render(view.build(state(toast=("ERR", 3))))
        self.assertEqual(self.lit(fb, 0, 4, 128, 1), 128)
        self.assertEqual(self.lit(fb, 0, 3, 128, 1), 0)
        self.assertEqual(self.lit(fb, 0, 44, 128, 1), 0)

    def test_fade_levels_monotonic(self):
        v = view.build(state(fired=(0,)))
        counts = [self.lit(softscreen.render(v, f), 37, 42, 12, 12) for f in range(4)]
        self.assertEqual(counts[0], 144)
        self.assertEqual(counts, sorted(counts, reverse=True))
        self.assertGreater(counts[3], 0)

    def test_inverted_label_is_always_six_wide(self):
        fb = softscreen.render(view.build(state(mode="STEP")))
        self.assertEqual(self.lit(fb, 0, 0, 36, 1), 36)
        self.assertEqual(self.lit(fb, 36, 0, 1, 9), 0)


if __name__ == "__main__":
    unittest.main()
