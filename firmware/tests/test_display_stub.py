"""display.py against a stand-in displayio: it builds, applies a View, steps the help sheet, plays the boot hand-off.
This checks the logic of the file, not the hardware: the real screen is untested on the P5 board until bring-up."""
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


class Palette(list):
    def __init__(self, n):
        super().__init__([0] * n)

    def make_transparent(self, i):
        pass


class TileGrid:
    def __init__(self, bitmap, pixel_shader=None, width=1, height=1, tile_width=None, tile_height=None, x=0, y=0):
        self.bitmap, self.width, self.height = bitmap, width, height
        self.tile_width = tile_width or bitmap.width
        self.tile_height = tile_height or bitmap.height
        self.x, self.y, self.hidden = x, y, False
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
from box import bootanim, pixfont, view as V  # noqa: E402


def tearDownModule():
    """Put the real (or missing) modules back, and forget box.pins and box.display, which were built on the fakes."""
    for k, v in SAVED.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v
    for k in ("box.display", "box.pins"):
        sys.modules.pop(k, None)


def state(**kw):
    s = {"pads": ["kick"] + [None] * 15, "tempo": 120, "resting": "KICK"}
    s.update(kw)
    return s


class DisplayStubTests(unittest.TestCase):
    def setUp(self):
        logs = []
        self.d = D.Display(object(), logs.append)
        self.logs = logs
        self.assertTrue(self.d.ok, logs)

    def test_builds_and_first_send_goes_out_in_pieces(self):
        self.d.show(V.build(state()))
        sends = 0
        while self.d.dirty and sends < 30:
            before = self.d.dev.refreshes
            self.d.refresh()
            self.assertEqual(self.d.dev.refreshes, before + 1)
            sends += 1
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
        self.d.show(V.build(state()))
        self.d.force()
        self.assertFalse(self.d.dirty)
        self.assertEqual(self.d.dev.refreshes, 1)
        self.assertEqual(self.d._shown, self.d._target)

    def test_a_step_tick_writes_only_the_cells_that_changed(self):
        steps = [True] + [False] * 15
        self.d.show(V.build(state(playing=True, steps=steps, head=0)))
        self.d.force()
        writes = [c.writes for c in self.d._strip]
        self.d.show(V.build(state(playing=True, steps=steps, head=1)))
        self.d.refresh()
        changed = [i for i, c in enumerate(self.d._strip) if c.writes != writes[i]]
        self.assertEqual(changed, [0, 1])

    def test_big_line_shows_the_text_in_inverted_tiles_for_an_error(self):
        self.d.show(V.build(state(toast=("OOPS", 3))))
        self.d.force()
        n = len(pixfont.F57_CHARS)
        first = self.d.big.tiles[0]
        self.assertGreaterEqual(first, n)             # inverted tiles come after the normal ones

    def test_help_sheet_wipes_in_one_band_per_send_and_out_again(self):
        self.d.show(V.build(state()))
        self.d.force()
        self.d.show(V.build(state(sheet=True)))
        seen = []
        for _ in range(6):
            if not self.d.dirty:
                break
            self.d.refresh()
            seen.append(self.d._bands)
        self.assertEqual(seen[-1], 3)
        self.assertEqual(sorted(seen), seen)
        self.assertFalse(self.d.dirty)
        self.d.show(V.build(state(sheet=False)))
        for _ in range(6):
            if not self.d.dirty:
                break
            self.d.refresh()
        self.assertEqual(self.d._bands, 0)
        self.assertTrue(all(g.hidden for g in self.d._sheet))

    def test_chip_tile_per_view(self):
        for s in (state(), state(mode="SOUND"), state(mode="PATTERN", held=True), state(live=True, playing=True),
                  state(locked=True), state(mic=True)):
            v = V.build(s)
            self.d.show(v)
            self.d.force()
            self.assertEqual(self.d.chip[0], V.CHIPS.index(tuple(v["chip"])))

    def test_map_and_strip_tiles_stay_inside_their_bitmaps(self):
        for mode in (None, "SOUND", "PATTERN", "TEMPO", "STEP", "MUTE"):
            self.d.show(V.build(state(mode=mode, steps=[True, False] * 8, head=3, playing=True, flash=2,
                                      fired=(0,), sel_muted=True)))
            self.d.force()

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
        self.assertTrue(d.play.hidden and d.strip_group.hidden)
        d.boot_card("TEAM 7", None)
        self.assertIsNotNone(d._card)
        d.splash_frame(29)
        stages = [bootanim.stage(ms, True) for ms in (2100, 2300, 3000, 3700, 3850, 3990, 4040, 4090)]
        for st in stages:
            d.boot_stage(st)
            if st[6]:
                self.assertFalse(d.play.hidden)
                self.assertFalse(d.strip_group.hidden)
                self.assertTrue(d.overlay.hidden)
        d.boot_stage(stages[2])
        self.assertFalse(d._card.hidden)                          # card up while held
        d.splash_end()
        self.assertIsNone(d._splash)
        self.assertIsNone(d._card)
        self.assertEqual(d.chip.x, 0)
        self.assertTrue(all(c.y == 56 for c in d._strip))
        self.assertTrue(d.dirty)


if __name__ == "__main__":
    unittest.main()
