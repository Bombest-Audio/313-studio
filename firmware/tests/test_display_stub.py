"""display.py against a stand-in displayio: it builds, draws a View, wipes a takeover in bands, fades hits, plays the
boot hand-off. The stand-in also composes its layers into pixels, so the box's TileGrids are checked against
softscreen.render, the reference picture. This checks the logic of the file, not the hardware: the real screen is
untested on the P5 board until bring-up."""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))


class Bitmap:
    def __init__(self, w, h, n):
        self.width, self.height = w, h
        self.px = {}

    def __setitem__(self, k, v):
        x, y = k
        assert 0 <= x < self.width and 0 <= y < self.height, "pixel %s outside %dx%d" % (k, self.width, self.height)
        self.px[k] = v

    def __getitem__(self, k):
        return self.px.get(k, 0)

    def fill(self, v):
        for y in range(self.height):
            for x in range(self.width):
                self.px[(x, y)] = v


class Palette(list):
    def __init__(self, n):
        super().__init__([0] * n)
        self.clear_ = set()

    def make_transparent(self, i):
        self.clear_.add(i)


def compose(root):
    """The stand-in screen as a softscreen frame: every shown layer drawn in order, like displayio does."""
    fb = [bytearray(128) for _ in range(64)]

    def draw(node, ox, oy, scale):
        if node.hidden:
            return
        if isinstance(node, Group):
            for child in node:
                draw(child, ox + node.x * scale, oy + node.y * scale, scale * node.scale)
            return
        pal = node.pixel_shader
        tw, th = node.tile_width, node.tile_height
        for ty in range(node.height):
            for tx in range(node.width):
                t = node.tiles[ty * node.width + tx]
                for y in range(th):
                    for x in range(tw):
                        c = node.bitmap[t * tw + x, y]
                        if c in pal.clear_:
                            continue
                        lit = 1 if pal[c] else 0
                        for sy in range(scale):
                            for sx in range(scale):
                                X = ox + (node.x + tx * tw + x) * scale + sx
                                Y = oy + (node.y + ty * th + y) * scale + sy
                                if 0 <= X < 128 and 0 <= Y < 64:
                                    fb[Y][X] = lit

    draw(root, 0, 0, 1)
    return fb


class TileGrid:
    def __init__(self, bitmap, pixel_shader=None, width=1, height=1, tile_width=None, tile_height=None, x=0, y=0):
        self.bitmap, self.width, self.height = bitmap, width, height
        self.tile_width = tile_width or bitmap.width
        self.tile_height = tile_height or bitmap.height
        self.x, self.y, self.hidden = x, y, False
        self.pixel_shader = pixel_shader
        self.tiles = [0] * (width * height)
        self.writes = 0

    def _i(self, i):
        if isinstance(i, tuple):                       # displayio takes (x, y) too
            i = i[1] * self.width + i[0]
        assert 0 <= i < len(self.tiles)
        return i

    def __setitem__(self, i, v):
        i = self._i(i)
        assert (v + 1) * self.tile_width <= self.bitmap.width, "tile %d is outside the bitmap" % v
        self.tiles[i] = v
        self.writes += 1

    def __getitem__(self, i):
        return self.tiles[self._i(i)]


class Group(list):
    def __init__(self, x=0, y=0, scale=1):
        super().__init__()
        self.x, self.y, self.scale, self.hidden = x, y, scale, False


def install_fakes():
    dio = types.ModuleType("displayio")
    dio.Bitmap, dio.Palette, dio.TileGrid, dio.Group = Bitmap, Palette, TileGrid, Group
    dio.release_displays = lambda: None
    dio.I2CDisplay = lambda i2c, device_address=0: object()
    sys.modules["displayio"] = dio
    sh = types.ModuleType("adafruit_displayio_sh1106")

    class SH1106:
        def __init__(self, bus, width, height, colstart=0, auto_refresh=True):
            self.refreshes = 0
            self.root_group = None

        def refresh(self, target_frames_per_second=None):
            self.refreshes += 1

    sh.SH1106 = SH1106
    sys.modules["adafruit_displayio_sh1106"] = sh
    board = types.ModuleType("board")
    board.__getattr__ = lambda name: name              # every pin name is just a name here
    sys.modules["board"] = board
    return dio


FAKED = ("displayio", "adafruit_displayio_sh1106", "board")
SAVED = {k: sys.modules.get(k) for k in FAKED}
install_fakes()
from box import display as D  # noqa: E402
from box import bootanim, pixfont, softscreen, view as V  # noqa: E402


def tearDownModule():
    """Put the real (or missing) modules back, and forget box.pins and box.display, which were built on the fakes."""
    for k, v in SAVED.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v
    for k in ("box.display", "box.pins"):
        sys.modules.pop(k, None)


PADS = ["kick", "snare", "hat", None, "clap"] + [None] * 11
STEPS = [True, False, False, False] * 4


def state(**kw):
    s = {"pads": PADS, "tempo": 120, "row_hits": STEPS, "steps": STEPS, "pattern_count": 3}
    s.update(kw)
    return s


SCREENS = [
    state(), state(playing=True, head=0, fired=(0, 2)), state(mode="SOUND", sel=1), state(mode="SOUND", held=True),
    state(mode="PATTERN", pattern=2), state(mode="PATTERN", pattern=3, chain=[1, 3]), state(mode="TEMPO", beat_count=2),
    state(mode="STEP", playing=True, head=4), state(mode="STEP", playing=True, head=1), state(mode="MUTE", muted=("kick",)),
    state(shift=True, mode="STEP"), state(live=True), state(live=True, playing=True, head=8), state(locked=True),
    state(mic=True, toast=("RECORD 2S", 2)), state(note="snare_drum", mode="SOUND"), state(hook_paused=True),
    state(knob=("TONE", "1800HZ", "")), state(knob=("DECAY", "350MS", ">")), state(knob=("DECAY", "90MS", "<")),
    state(toast=("ERR L12", 3)), state(toast=("RESET KICK", 2)), state(save_bar=0.0), state(save_bar=0.5),
    state(save_bar=1.0), state(toast=("SAVED", 2), glitch=True), state(toast=("NO SAVE", 3), knob=("TONE", "1", "")),
]


class DisplayStubTests(unittest.TestCase):
    def setUp(self):
        logs = []
        self.d = D.Display(object(), logs.append)
        self.logs = logs
        self.assertTrue(self.d.ok, logs)

    def send_all(self, now=None, limit=40):
        sends = 0
        while self.d.dirty and sends < limit:
            self.d.refresh(now)
            sends += 1
        return sends

    def test_every_screen_matches_the_reference_picture(self):
        for s in SCREENS:
            v = V.build(s)
            self.d.show(v)
            self.d.force()
            got, want = compose(self.d.root), softscreen.render(v)
            if got != want:
                diff = sum(got[y][x] != want[y][x] for y in range(64) for x in range(128))
                self.fail("%s: %d pixels differ\n%s" % (v, diff, softscreen.ascii_art(got)))

    def test_screens_reached_in_budgeted_pieces_match_too(self):
        for s in SCREENS:
            v = V.build(s)
            self.d.show(v)
            self.send_all()
            self.assertEqual(compose(self.d.root), softscreen.render(v), v)

    def test_builds_and_first_send_goes_out_in_pieces(self):
        self.d.show(V.build(state(mode="SOUND")))
        sends = self.send_all()
        self.assertFalse(self.d.dirty)
        self.assertGreater(sends, 1)                  # the first full draw is bigger than one 12 ms budget
        self.assertEqual(self.d._shown, self.d._target)

    def test_nothing_changed_means_no_send(self):
        self.d.show(V.build(state()))
        self.d.force()
        n = self.d.dev.refreshes
        self.d.show(V.build(state()))
        self.d.refresh()
        self.assertEqual(self.d.dev.refreshes, n)

    def test_force_sends_everything_at_once(self):
        self.d.show(V.build(state(mode="MUTE")))
        self.d.force()
        self.assertFalse(self.d.dirty)
        self.assertEqual(self.d.dev.refreshes, 1)
        self.assertEqual(self.d._shown, self.d._target)

    def test_a_forced_takeover_while_playing_is_whole(self):
        self.d.show(V.build(state(playing=True, head=3)))
        self.d.force()
        v = V.build(state(playing=True, head=3, mic=True, toast=("RECORD 2S", 2)))
        self.d.show(v)
        self.d.force()
        self.assertEqual(compose(self.d.root), softscreen.render(v))
        self.assertFalse(self.d.dirty)

    def test_the_first_refresh_after_the_boot_hand_off_keeps_working(self):
        """The boot's last stage re-draws the play screen: a View that did not change must not stop the screen."""
        self.d.show(V.build(state()))
        self.d.force()
        self.d._boot = object()
        self.d.dirty = True
        self.d._ready()
        self.d._redraw = True
        self.d.refresh(1000)
        self.assertTrue(self.d.ok, self.logs)
        self.assertEqual(compose(self.d.root), softscreen.render(V.build(state())))

    def test_a_layer_changed_by_the_boot_is_sent_even_if_the_view_is_the_same(self):
        self.d.show(V.build(state()))
        self.send_all(1000)
        n = self.d.dev.refreshes
        self.d._redraw = True
        self.d.dirty = True
        self.d.refresh(1100)
        self.assertEqual(self.d.dev.refreshes, n + 1)

    def test_a_hit_on_a_tile_that_is_already_solid_fades_again(self):
        self.d.step_ms = 100
        v = V.build(state(playing=True, head=0, fired=(0,)))
        self.d.show(v)
        self.send_all(1000)
        self.d.refresh(1090)                         # (the fade is down to its last level)
        self.d._age_fades(self.d._shown, 1090, None)
        self.assertGreater(self.d._fade[0], 0)
        self.d.hit((0,))
        self.d._age_fades(self.d._shown, 1100, None)
        self.assertEqual(self.d._fade[0], 0)
        self.assertEqual(self.d._hit_at[0], 1100)

    def test_hits_are_not_kept_when_nothing_will_send_them(self):
        self.d.ok = False
        for _ in range(100):
            self.d.hit((0, 1, 2))
        self.assertEqual(self.d._rehit, [])
        self.d.ok = True
        for _ in range(100):
            self.d.hit((0, 1, 2))
        self.assertLessEqual(len(self.d._rehit), 35)

    def test_a_hit_fade_ends_when_a_mode_takes_the_grid(self):
        self.d.step_ms = 100
        self.d.show(V.build(state(fired=(0,))))
        self.send_all(1000)
        self.d._age_fades(self.d._shown, 1075, None)
        self.assertGreater(self.d._fade[0], 0)
        self.d.show(V.build(state(mode="SOUND", sel=0)))
        self.send_all(1080)
        self.d._age_fades(self.d._shown, 1090, None)
        self.assertEqual(compose(self.d.root), softscreen.render(V.build(state(mode="SOUND", sel=0))))

    def test_a_missing_character_is_a_blank_like_the_reference(self):
        v = V.build(state(knob=("DON'T", "A~", "")))
        self.d.show(v)
        self.d.force()
        self.assertEqual(compose(self.d.root), softscreen.render(v))

    def test_a_step_tick_writes_only_the_cells_that_changed(self):
        self.d.show(V.build(state(playing=True, head=0)))
        self.d.force()
        writes = [c.writes for c in self.d._row]
        self.d.show(V.build(state(playing=True, head=1)))
        self.d.refresh()
        changed = [i for i, c in enumerate(self.d._row) if c.writes != writes[i]]
        self.assertEqual(changed, [0, 1])

    def test_an_error_is_black_letters_on_a_white_band(self):
        self.d.show(V.build(state(toast=("OOPS", 3))))
        self.d.force()
        self.assertIs(self.d._values[3][0][1].tiles.pixel_shader, self.d._ink)
        self.assertFalse(self.d._inv[0].hidden)
        self.d.show(V.build(state(toast=("OK", 2))))
        self.d.force()
        self.assertIs(self.d._values[3][0][1].tiles.pixel_shader, self.d.pal)
        self.assertTrue(self.d._inv[0].hidden)

    def test_takeover_hides_the_grid_and_keeps_the_row(self):
        self.d.show(V.build(state(playing=True, head=3)))
        self.d.force()
        self.d.show(V.build(state(playing=True, head=3, knob=("TONE", "2400", ""))))
        self.send_all()
        fb = compose(self.d.root)
        self.assertTrue(all(not b.hidden for b in self.d._bands))
        self.assertEqual(fb[58][1 + 8 * 3], 1)                           # the playhead is still drawn
        self.assertEqual(fb[42][37], 0)                                  # pad 1's tile is covered

    def test_wipe_takes_seven_sends_while_playing(self):
        self.d.show(V.build(state(playing=True, head=3)))
        self.d.force()
        self.d.show(V.build(state(playing=True, head=3, knob=("TONE", "2400", ""))))
        seen = []
        while self.d.dirty:
            self.d.refresh()
            seen.append("".join("0" if b.hidden else "1" for b in self.d._bands))
        self.assertEqual(seen, ["1" * k + "0" * (7 - k) for k in range(1, 8)])
        self.d.show(V.build(state(playing=True, head=3)))
        seen = []
        while self.d.dirty:
            self.d.refresh()
            seen.append("".join("0" if b.hidden else "1" for b in self.d._bands))
        self.assertEqual(seen[-7:], ["0" * k + "1" * (7 - k) for k in range(1, 8)])     # out, top down too

    def test_wipe_is_one_send_while_stopped(self):
        self.d.show(V.build(state()))
        self.d.force()
        n = self.d.dev.refreshes
        self.d.show(V.build(state(knob=("TONE", "2400", ""))))
        self.d.refresh()
        self.assertFalse(self.d.dirty)
        self.assertEqual(self.d.dev.refreshes, n + 1)
        self.assertTrue(all(not b.hidden for b in self.d._bands))

    def test_each_wipe_send_fits_the_budget(self):
        old = V.build(state(playing=True, head=3))
        new = V.build(state(playing=True, head=3, knob=("TONE", "2400", "")))
        shown = old
        while True:
            now, _ = V.plan(shown, new)
            if not now:
                break
            self.assertLessEqual(sum(a[2] for a in now), V.REFRESH_BUDGET_MS)
            shown = V.merge(shown, new, now)

    def test_a_hit_fades_over_the_step_then_stops_asking(self):
        d = self.d
        d.step_ms = 120
        d.show(V.build(state(playing=True, head=0)))
        d.force()
        d.show(V.build(state(playing=True, head=0, fired=(0,))))
        d.refresh(1000)
        self.assertEqual(d._grid[0][0], V.GRID_CODES.index("S"))
        self.assertTrue(d.fading and d.dirty)
        levels = []
        for t in (1031, 1061, 1091, 1200):
            d.refresh(t)
            levels.append(d._fade[0])
        self.assertEqual(levels, [1, 2, 3, 3])
        self.assertFalse(d.fading)
        self.assertFalse(d.dirty)
        fb = compose(d.root)
        self.assertEqual(fb, softscreen.render(V.build(state(playing=True, head=0, fired=(0,))), 3))

    def test_fades_only_on_home_grids(self):
        d = self.d
        d.show(V.build(state(mode="SOUND", sel=0)))
        d.refresh(0)
        self.send_all(0)
        self.assertFalse(d.fading)

    def test_marks_and_label_on_their_strips(self):
        self.d.show(V.build(state(mode="STEP", shift=True, hook_paused=True)))
        self.d.force()
        n = len(pixfont.F57_CHARS)
        self.assertGreaterEqual(self.d.shift_mark.tiles.tiles[0], n)       # inverted S
        self.assertGreaterEqual(self.d.label.tiles.tiles[5], n)            # an inverted label is always 6 wide

    def test_missing_splash_is_skipped_and_logged(self):
        self.assertIsNone(self.d.splash_begin("/no/such/file"))
        self.assertIsNone(self.d._splash)
        self.assertTrue(any("boot animation skipped" in l for l in self.logs))
        self.d.boot_stage((0, 0, 0, False, None, 0, False))      # ignored while no splash is open
        self.assertFalse(self.d.play.hidden)

    def test_boot_hand_off_with_card(self):
        d = self.d
        bt = types.ModuleType("bitmaptools")
        bt.readinto = lambda bitmap, f, bits_per_pixel=1, reverse_pixels_in_element=False: f.read(1024)
        sys.modules["bitmaptools"] = bt
        try:
            info = d.splash_begin(os.path.join(ROOT, "CIRCUITPY", "splash.bin"))
        finally:
            sys.modules.pop("bitmaptools", None)
        self.assertEqual(info, (30, 50))
        self.assertTrue(d.play.hidden and d.row_group.hidden)
        d.boot_card("TEAM 7", None)
        self.assertIsNotNone(d._card)
        d.splash_frame(29)
        stages = [bootanim.stage(ms, True) for ms in (2100, 2300, 3000, 3700, 3850, 3990, 4040, 4090, 4140)]
        for st in stages:
            d.boot_stage(st)
            if st[4] is not None and st[4] < 4:
                self.assertTrue(all(c.y < softscreen.ROW_Y for c in d._row))   # the rule is still falling
            if st[6]:
                self.assertFalse(d.play.hidden)
                self.assertFalse(d.row_group.hidden)
                self.assertTrue(all(c.y == softscreen.ROW_Y for c in d._row))
                self.assertEqual(d.overlay[0, 0], st[5])                 # the grid dithers in above the row
                self.assertEqual(d.overlay[0, 7], 0)                     # the row itself is never hidden
        d.boot_stage(stages[2])
        self.assertFalse(d._card.hidden)                          # card up while held
        d.splash_end()
        self.assertIsNone(d._splash)
        self.assertIsNone(d._card)
        self.assertTrue(d.overlay.hidden)
        self.assertTrue(all(c.y == softscreen.ROW_Y for c in d._row))
        self.assertTrue(d.dirty)


class SendCostTests(unittest.TestCase):
    """display.send_ms(): what the next refresh() will really cost, so the engine starts a send only where it fits.
    On the box a takeover changing its text took about 40 ms while the model said 22 to 30."""

    def setUp(self):
        self.d = D.Display(object(), lambda line: None)
        self.d.show(V.build(state(playing=True, head=0)))
        while self.d.dirty:
            self.d.refresh(0)
        self.clock = [0]
        self.saved = D._now_ns
        D._now_ns = lambda: self.clock[0]
        self.addCleanup(setattr, D, "_now_ns", self.saved)

    def planned(self):
        send, _ = V.plan(self.d._shown, self.d._target, V.REFRESH_BUDGET_MS - V.SEND_PYTHON_MS)
        return sum(a[2] for a in send) + V.SEND_PYTHON_MS

    def test_nothing_waiting_costs_nothing(self):
        self.assertEqual(self.d.send_ms(), 0)

    def test_a_takeover_costs_what_the_plan_sends(self):
        self.d.show(V.build(state(playing=True, head=1, knob=("DECAY", "350MS", ">"))))
        self.assertAlmostEqual(self.d.send_ms(), self.planned(), delta=1)

    def test_the_plan_is_made_once_for_asking_and_sending(self):
        calls = []
        real = V.plan

        def counting(*a, **k):
            calls.append(1)
            return real(*a, **k)
        V.plan = counting
        self.addCleanup(setattr, V, "plan", real)
        self.d.show(V.build(state(playing=True, head=1, knob=("TONE", "1800HZ", ""))))
        self.d.send_ms()
        self.d.refresh(10)
        self.assertEqual(len(calls), 1)             # planning costs about 4 ms on the box

    def test_learns_when_sends_take_longer_than_planned(self):
        self.d.show(V.build(state(playing=True, head=1, knob=("TONE", "1800HZ", ""))))
        planned = self.d.send_ms()
        real = self.d.dev.refresh

        def slow(**k):
            self.clock[0] += int(planned * 2 * 1e6)   # the send really takes twice the plan
            real(**k)
        self.d.dev.refresh = slow
        self.d.refresh(10)
        self.d.show(V.build(state(playing=True, head=2, knob=("TONE", "900HZ", ""))))
        self.assertGreaterEqual(self.d.send_ms(), 1.8 * self.planned())

    def test_learns_from_a_slow_fade_only_send(self):
        self.d.show(V.build(state(playing=True, head=0, fired=(0,))))
        while self.d.dirty and self.d._sent_for is not self.d._target:
            self.d.refresh(0)
        self.assertTrue(self.d.fading)
        baseline = self.d.send_ms()
        refresh = self.d.dev.refresh

        def slow(**kwargs):
            self.clock[0] += int(baseline * 2 * 1e6)
            refresh(**kwargs)

        self.d.dev.refresh = slow
        self.d.refresh(40)
        self.assertGreaterEqual(self.d.send_ms(), 1.8 * baseline)


class TakeoverCostTests(unittest.TestCase):
    def test_a_takeover_changing_its_text_costs_what_the_box_measured(self):
        a = V.build(state(knob=("DECAY", "350MS", "<")))["take"]
        b = V.build(state(knob=("DECAY", "50MS", "<")))["take"]
        self.assertGreaterEqual(V._take_change_ms(a, b), 35)    # measured 37 ms on the box (2026-11-22)


if __name__ == "__main__":
    unittest.main()
