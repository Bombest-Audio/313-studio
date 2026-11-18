"""The View: what the OLED shows for every state, built from plain state. And the cost plan, and the pixel renderer."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box import pixfont, softscreen, view  # noqa: E402

PADS = ["kick", "snare", "hat_closed", "hat_open", "clap", "tom_low", "tom_high", "cowbell",
        "rim", "clave", "shaker", "crash", "conga_low", "conga_high", None, None]
KNOBS = [("TONE", "2400HZ", ""), ("DECAY", "350MS", ""), ("ECHO", "0%", "")]


def state(**kw):
    s = dict(pads=PADS, sel=0, steps=[1, 0, 0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0], knobs=KNOBS,
             pattern=1, pattern_count=3, tempo=120, resting="KICK")
    s.update(kw)
    return s


def px(fb, x, y):
    return fb[y][x]


class ChipTests(unittest.TestCase):
    def test_chip_per_state(self):
        cases = [
            (dict(), ["HOME", "plain"]),
            (dict(mode="SOUND"), ["SOUND", "fill"]),
            (dict(mode="SOUND", held=True), ["SOUND", "outline"]),
            (dict(mode="PATTERN"), ["PATTERN", "fill"]),
            (dict(live=True), ["LIVE", "outline"]),
            (dict(live=True, playing=True), ["REC", "fill"]),
            (dict(locked=True), ["DEMO", "fill"]),
            (dict(mic=True), ["MIC", "fill"]),
            (dict(live=True, mode="STEP"), ["LIVE", "outline"]),          # LIVE outranks the mode
        ]
        for kw, chip in cases:
            self.assertEqual(view.build(state(**kw))["chip"], chip, kw)

    def test_header_mode_shift_live_together(self):
        v = view.build(state(mode="STEP", shift=True, playing=True, step=4, hook_paused=True))
        self.assertEqual(v["chip"], ["STEP", "fill"])
        self.assertTrue(v["shift"])
        self.assertTrue(v["hook"])
        self.assertEqual(v["transport"], "playinv")

    def test_status_text(self):
        self.assertEqual(view.build(state())["status"], "P1  120BPM")
        self.assertEqual(view.build(state(pattern=12, tempo=95))["status"], "P12  95BPM")
        self.assertEqual(view.build(state(pattern=1, queued=3))["status"], "P1>3 120")

    def test_transport(self):
        self.assertEqual(view.build(state())["transport"], "stop")
        self.assertEqual(view.build(state(playing=True, step=1))["transport"], "play")
        self.assertEqual(view.build(state(playing=True, step=8))["transport"], "playinv")
        self.assertEqual(view.build(state(playing=True, live=True))["transport"], "rec")


class MapTests(unittest.TestCase):
    def test_map_meaning_home(self):
        m = view.build(state(muted={"snare"}, fired={2}))["map"]
        self.assertEqual(m[0], "M")                  # selected
        self.assertEqual(m[1], "X")                  # muted
        self.assertEqual(m[2], "S")                  # fired this step
        self.assertEqual(m[3], "O")                  # has a sound
        self.assertEqual(m[15], "D")                 # empty

    def test_map_sound(self):
        m = view.build(state(mode="SOUND", sel=1))["map"]
        self.assertEqual((m[1], m[0], m[14]), ("S", "O", "D"))

    def test_map_pattern_has_plus_for_next_free(self):
        m = view.build(state(mode="PATTERN", pattern=2, pattern_count=3))["map"]
        self.assertEqual(m[:5], "OSOPB")

    def test_map_pattern_full_has_no_plus(self):
        m = view.build(state(mode="PATTERN", pattern=1, pattern_count=16))["map"]
        self.assertNotIn("P", m)

    def test_queued_pattern_blinks(self):
        on = view.build(state(mode="PATTERN", pattern=1, queued=3, blink=True))["map"]
        off = view.build(state(mode="PATTERN", pattern=1, queued=3, blink=False))["map"]
        self.assertEqual((on[2], off[2]), ("S", "O"))

    def test_map_tempo_counts_taps_on_bottom_row(self):
        m = view.build(state(mode="TEMPO", beat_count=2))["map"]
        self.assertEqual(m[:4], "SSOO")
        self.assertNotIn("S", m[4:])

    def test_map_step_playhead_hole_and_mark(self):
        lit = view.build(state(mode="STEP", head=3))["map"]
        unlit = view.build(state(mode="STEP", head=2))["map"]
        self.assertEqual(lit[3], "H")
        self.assertEqual(unlit[2], "M")

    def test_map_mute(self):
        m = view.build(state(mode="MUTE", muted={"kick", "tom_high"}))["map"]
        self.assertEqual((m[0], m[6], m[1], m[15]), ("X", "X", "O", "D"))

    def test_map_bottom_left_is_pad_1(self):
        self.assertEqual(softscreen.map_xy(0), (2, 48))
        self.assertEqual(softscreen.map_xy(15), (26, 24))
        self.assertEqual(softscreen.map_xy(3), (26, 48))


class StripTests(unittest.TestCase):
    def test_strip_shows_selected_sound(self):
        strip = view.build(state())["strip"]
        self.assertEqual([i for i, f in enumerate(strip) if f & view.ON], [0, 3, 8, 10])

    def test_playhead_only_while_playing(self):
        self.assertEqual(sum(1 for f in view.build(state(head=4))["strip"] if f & view.HEAD), 0)
        strip = view.build(state(head=4, playing=True))["strip"]
        self.assertTrue(strip[4] & view.HEAD)

    def test_playhead_visible_on_lit_and_unlit(self):
        for head in (3, 4):                                     # step 4 is lit, step 5 is not
            fb = softscreen.render(view.build(state(head=head, playing=True)))
            self.assertEqual([px(fb, 8 * head + 3, 56), px(fb, 8 * head + 3, 57)], [1, 1])
            self.assertEqual(px(fb, 8 * head + 3, 58), 0)       # row 2 is a gap above the bar

    def test_muted_sound_dims_strip(self):
        strip = view.build(state(sel_muted=True))["strip"]
        self.assertTrue(strip[0] & view.DIM)

    def test_flash(self):
        strip = view.build(state(flash=8))["strip"]
        self.assertTrue(strip[8] & view.FLASH)


class LineTests(unittest.TestCase):
    def test_info_lines_per_state(self):
        a = lambda **kw: view.build(state(**kw))["lines"]  # noqa: E731
        self.assertEqual(a()[0], "PADS PLAY")
        self.assertEqual(a(mode="SOUND")[0], "PAD = PICK")
        self.assertEqual(a(mode="PATTERN")[0], "PAD = PATTERN")
        self.assertEqual(a(mode="TEMPO")[0], "TAP IN TIME")
        self.assertEqual(a(mode="STEP")[0], "PAD = STEP")
        self.assertEqual(a(mode="MUTE")[0], "PAD = MUTE")
        self.assertEqual(a(live=True)[0], "PLAY TO REC")
        self.assertEqual(a(live=True, playing=True)[0], "HITS RECORD")
        self.assertEqual(a(shift=True)[0], "SHIFT=2ND JOB")
        self.assertEqual(a(locked=True), ["PADS + PLAY", "", "KNOBS LOCKED", ""])

    def test_exit_line(self):
        self.assertEqual(view.build(state(mode="STEP"))["lines"][3], "TAP AGAIN=EXIT")
        self.assertEqual(view.build(state(mode="STEP", held=True))["lines"][3], "LET GO = BACK")

    def test_fx_turn_shows_on_line_d_then_exit(self):
        shown = view.build(state(mode="STEP", show_fx=True))["lines"][3]
        self.assertEqual(shown, "ECHO       0% ")
        self.assertEqual(view.build(state(mode="STEP"))["lines"][3], "TAP AGAIN=EXIT")

    def test_knob_line_format(self):
        self.assertEqual(view.kline("TONE", "2400HZ"), "TONE   2400HZ ")
        self.assertEqual(view.kline("DECAY", "350MS", ">"), "DECAY   350MS>")

    def test_hints_fit_14_columns(self):
        for text in list(view.HINTS.values()) + [view.EXIT_LATCHED, view.EXIT_HELD, "SHIFT=2ND JOB", "PADS + PLAY",
                                                 "KNOBS LOCKED", "PLAY TO REC", "HITS RECORD"]:
            self.assertLessEqual(len(text), view.LINE_COLS, text)
        for line in view.build(state(mode="PATTERN"))["lines"]:
            self.assertLessEqual(len(line), view.LINE_COLS)


class BigLineTests(unittest.TestCase):
    def test_toast_replaces_resting(self):
        v = view.build(state(toast=("SAVED", 2)))
        self.assertEqual((v["big"], v["bigStyle"]), ("SAVED", "plain"))

    def test_error_is_inverted(self):
        v = view.build(state(toast=("NO SAVE", 3)))
        self.assertEqual(v["bigStyle"], "inv")

    def test_save_bar(self):
        v = view.build(state(resting="SAVE", save_bar=0.5))
        self.assertEqual((v["bigStyle"], v["bar"]), ("bar", 0.5))

    def test_sheet_only_when_asked_and_not_locked(self):
        self.assertTrue(view.build(state(sheet=True))["sheet"])
        self.assertFalse(view.build(state(sheet=True, locked=True))["sheet"])
        self.assertFalse(view.build(state())["sheet"])


class FontTests(unittest.TestCase):
    def test_all_glyphs_exist(self):
        for ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 +-%>:<./!?#=" + pixfont.PLAY + pixfont.STOP + pixfont.REC:
            rows = pixfont.glyph57(ch)
            self.assertEqual(len(rows), 7, ch)
            self.assertTrue(all(len(r) == 5 for r in rows), ch)

    def test_every_screen_string_has_glyphs(self):
        texts = list(view.HINTS.values()) + list(view.SHEET) + [view.EXIT_LATCHED, view.EXIT_HELD]
        for t in texts:
            for ch in t:
                self.assertIn(ch, pixfont.F57, "%r in %r" % (ch, t))

    def test_lower_case_maps_to_upper(self):
        self.assertEqual(pixfont.glyph57("a"), pixfont.glyph57("A"))


class RenderTests(unittest.TestCase):
    def test_map_tile_corner_pixels(self):
        fb = softscreen.render(view.build(state(mode="SOUND", sel=0)))
        x, y = softscreen.map_xy(0)
        self.assertEqual(px(fb, x + 3, y + 3), 1)         # solid
        x2, y2 = softscreen.map_xy(1)
        self.assertEqual((px(fb, x2, y2), px(fb, x2 + 3, y2 + 3)), (1, 0))      # outline: edge lit, centre dark

    def test_rule_row(self):
        fb = softscreen.render(view.build(state()))
        self.assertTrue(all(fb[23]))

    def test_error_bar_is_white_with_dark_text(self):
        fb = softscreen.render(view.build(state(toast=("NO SAVE", 3))))
        self.assertEqual(px(fb, 110, 15), 1)
        self.assertEqual(sum(fb[10][4:124]) < 120, True)       # text holes in the bar

    def test_shift_badge_is_inverted_s(self):
        fb = softscreen.render(view.build(state(shift=True)))
        self.assertEqual(px(fb, 108, 0), 1)                    # white tile corner

    def test_sheet_covers_big_line_not_header_or_strip(self):
        v = view.build(state(sheet=True))
        fb = softscreen.render(v)
        plain = softscreen.render(view.build(state()))
        self.assertEqual(fb[0], plain[0])                      # header untouched
        self.assertEqual(fb[60], plain[60])                    # strip untouched
        self.assertNotEqual(fb[12], plain[12])                 # big line covered

    def test_chip_fill_is_white_with_dark_text(self):
        fb = softscreen.render(view.build(state(mode="SOUND")))
        self.assertEqual(px(fb, 0, 0), 1)
        self.assertEqual(px(fb, 45, 8), 1)


class PlanTests(unittest.TestCase):
    def test_cost_model_matches_spec(self):
        self.assertAlmostEqual(view.cost(8, 1), 0.536, places=2)
        self.assertAlmostEqual(view.cost(128, 1), 5.576, places=2)
        self.assertAlmostEqual(view.cost(120, 2), 10.28, places=2)

    def test_budget_splits_mode_change(self):
        old = view.build(state())
        new = view.build(state(mode="STEP", resting="KICK"))
        now, later = view.plan(old, new)
        self.assertLessEqual(sum(a[2] for a in now), view.REFRESH_BUDGET_MS)
        keys = [a[1] for a in now]
        self.assertIn("chip", keys)                             # the chip goes first
        self.assertTrue(later)                                  # the rest waits for the next refresh
        self.assertEqual([a[0] for a in now + later], sorted(a[0] for a in now + later))

    def test_step_tick_under_budget(self):
        old = view.build(state(playing=True, step=3, head=3))
        new = view.build(state(playing=True, step=4, head=4, fired={0, 2}))
        now, later = view.plan(old, new)
        self.assertEqual(later, [])
        self.assertLess(sum(a[2] for a in now), view.REFRESH_BUDGET_MS)

    def test_one_big_area_still_sent(self):
        now, later = view.plan(None, view.build(state(sheet=True)), budget=1)
        self.assertEqual(len(now), 1)

    def test_no_change_no_areas(self):
        v = view.build(state())
        self.assertEqual(view.areas(v, v), [])

    def test_map_flashes_go_last(self):
        old = view.build(state())
        new = view.build(state(fired={3}))
        self.assertEqual(view.areas(old, new)[0][0], 5)


if __name__ == "__main__":
    unittest.main()


class StepTickBudgetTests(unittest.TestCase):
    """Spec C: a step tick sends only the playhead cells, the transport and a map flash, inside one 12 ms budget."""

    def test_step_tick_fits_the_budget_in_every_mode(self):
        pads = ["kick"] + [None] * 15
        steps = [True, False] * 8
        for mode in (None, "SOUND", "PATTERN", "TEMPO", "STEP", "MUTE"):
            a = view.build({"pads": pads, "mode": mode, "playing": True, "steps": steps, "head": 3})
            b = view.build({"pads": pads, "mode": mode, "playing": True, "steps": steps, "head": 4,
                         "fired": (0,)})
            now, later = view.plan(a, b)
            self.assertEqual(later, [], mode)
            self.assertLessEqual(sum(x[2] for x in now), view.REFRESH_BUDGET_MS, mode)

    def test_no_dither_while_playing(self):
        # the Bayer overlay belongs to the boot only: no View field asks for it
        v = view.build({"pads": [None] * 16, "playing": True})
        self.assertFalse([k for k in v if "dither" in k or "overlay" in k])
