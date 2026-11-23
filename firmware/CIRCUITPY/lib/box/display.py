# The 1.3 in OLED (128 x 64, mono): the screens in docs/box-ux.md B. CircuitPython only. UNTESTED ON THE P5 BOARD until
# bring-up: the logic of what to send is in view.py (tested on CPython); this file only moves it into displayio.
# Driver chip: SH1106 with colstart=2, confirmed on the first board with lessons/01_screen. OLED_DRIVER in pins.py.
#
# Every screen update stops the main loop (and audio buffer refills) while it is sent, so this file is built to
# send as little as possible. Measured with lessons/01_screen/probe_screen.py and probe_text.py:
#   - A full redraw takes ~45-50 ms. Only changed areas are sent, and their cost grows with their size.
#   - The SH1106 is sent 8-row "pages". The takeover is cut into one band per page, so a wipe sends one page per
#     refresh (about 8 ms on the 400 kHz bus; a two-page band took 12 to 15 ms, over the budget).
#   - Text uses TextGrid (one tile per character), not Label: a changed digit costs ~2 ms instead of ~12 ms.
#   - The pad grid and the step row are 16 TileGrids each, so one changed pad sends one 12 x 12 area.
#   - auto_refresh is off. The engine calls refresh() right after a step fires, the moment furthest from the next step.
#   - show() only records the View the engine wants. refresh() sends what view.plan() says fits in the budget
#     (12 ms) and leaves the rest for the next refresh, so no send while the beat plays gets long. Hit fades go last.
import time

import displayio
from . import bootanim, pixfont, softscreen
from . import pins as P
from . import view as V
from .textgrid import TextGrid

_now_ns = time.monotonic_ns      # tests replace it to make a send take a chosen time
SLOW_MAX = 4.0                   # a learned send can be at most this many times its plan
SLOW_DECAY = 0.97                # each send lets the learned slowness fall back a little

W, H = 128, 64
INV = 0x100                      # add to a character's code to ask the font for its inverted tile
BAYER = softscreen.BAYER
BAND_Y = (0, 8, 16, 24, 32, 40, 48, 56)   # the takeover's seven bands, top down, one 8-row page each
BIG = 3                          # the large takeover value: drawn from glyphs made 3 times bigger, cut on page edges
BIG_Y = 20                       # where it starts (softscreen.take_layout), and where the pages cut it: y24, 32, 40
BIG_CUTS = ((20, 24), (24, 32), (32, 40), (40, 41))
FADE_TILES = 3                   # faded copies of the solid tile: Bayer 4, 8, 12


class _Glyph:
    def __init__(self, tile_index):
        self.tile_index = tile_index


class _Font:
    """Just enough of a bitmap font for TextGrid: get_glyph(code).tile_index. Codes at or above INV are inverted."""

    def __init__(self, chars, w, h):
        self.chars = chars
        self.w, self.h = w, h
        self._n = len(chars)

    def get_bounding_box(self):
        return self.w, self.h

    def get_glyph(self, code):
        inverted = code >= INV
        ch = chr(code - INV if inverted else code)
        i = self.chars.find(ch)
        if i < 0:
            i = self.chars.find(ch.upper())
        if i < 0:
            i = self.chars.find(" ")                  # a character the font lacks is a blank, as in pixfont.glyph57
        if i < 0:
            return None
        return _Glyph(i + (self._n if inverted else 0))


def _font_bitmap(chars, row0, height, first=0):
    """One bitmap of every glyph, then every glyph inverted, in tiles 6 wide and `height` tall. row0: the tile row the
    glyph's row `first` lands on. first: the glyph row a tile starts at, so a tall glyph can be cut into two pieces."""
    n = len(chars)
    bm = displayio.Bitmap(6 * n * 2, height, 2)
    for i, ch in enumerate(chars):
        rows = pixfont.glyph57(ch)
        for y in range(height):
            gy = y - row0 + first
            line = rows[gy] if 0 <= gy < 7 and y >= row0 else None
            for x in range(6):
                lit = line is not None and x < 5 and line[x] == "#"
                bm[6 * i + x, y] = 1 if lit else 0
                bm[6 * (n + i) + x, y] = 0 if lit else 1
    return bm


def _big_font_bitmap(chars, y0, y1):
    """Every glyph drawn BIG times bigger (tiles 6 * BIG wide), keeping only rows y0 to y1 of a value drawn at BIG_Y.
    No inverted copies: an error's value is drawn black by swapping the palette."""
    n = len(chars)
    w = 6 * BIG
    bm = displayio.Bitmap(w * n, y1 - y0, 2)
    for i, ch in enumerate(chars):
        rows = pixfont.glyph57(ch)
        for y in range(y0, y1):
            line = rows[(y - BIG_Y) // BIG]
            for gx in range(5):
                if line[gx] == "#":
                    for k in range(BIG):
                        bm[w * i + gx * BIG + k, y - y0] = 1
    return bm


def _copy(fb, bm, ox, oy, x0, y0, w, h):
    """Copy a w x h area of a softscreen frame (top-left x0, y0) into a bitmap at (ox, oy)."""
    for y in range(h):
        row = fb[y0 + y]
        for x in range(w):
            bm[ox + x, oy + y] = row[x0 + x]


def _solid(w, h):
    bm = displayio.Bitmap(w, h, 2)
    bm.fill(1)
    return bm


class Display:
    def __init__(self, i2c, log):
        self.ok = False
        self.dirty = False                 # something changed that refresh() hasn't sent yet
        self.step_ms = 125                 # how long one step lasts: hit fades run over it. The engine keeps it set
        self._log = log
        self._splash = None                # the open splash.bin, the bitmap and the picture on top while the boot plays
        self._shown = None                 # the View the TileGrids hold now
        self._target = None                # the View the engine wants
        self._boot = None                  # the last boot stage shown
        self._card = None                  # the team card layer while the boot plays
        self._hit_at = [None] * 16         # when each pad tile turned solid on a home grid, for its fade
        self._fade = [0] * 16              # the fade level each solid tile shows now
        self._bar = 0                      # columns of the save bar filled
        self._rehit = []                   # pads hit again while their tile was still solid: the fade starts over
        self._redraw = False               # a boot layer changed: send even if the View did not
        self._sent_for = None              # the target the last plan was made for, when nothing of it was left
        self._planned = None               # (old, target, (send, later)): a plan made by send_ms(), reused by _send
        self._slow = 1.0                   # how much longer than planned recent sends really took (learned)
        self._take_set = {}                # what the takeover's pieces hold now, so a change touches only what moved
        try:
            displayio.release_displays()
            try:
                from i2cdisplaybus import I2CDisplayBus                      # CircuitPython 10
                bus = I2CDisplayBus(i2c, device_address=P.I2C_BUILT_IN["OLED"])
            except ImportError:
                bus = displayio.I2CDisplay(i2c, device_address=P.I2C_BUILT_IN["OLED"])   # 9.x
            if getattr(P, "OLED_DRIVER", "SH1106") == "SSD1306":
                from adafruit_displayio_ssd1306 import SSD1306
                self.dev = SSD1306(bus, width=W, height=H, auto_refresh=False)
            else:
                from adafruit_displayio_sh1106 import SH1106
                self.dev = SH1106(bus, width=W, height=H, colstart=2, auto_refresh=False)
            self._build()
            self.dev.root_group = self.root
            self.dirty = True
            self.ok = True
        except Exception as e:  # noqa: BLE001 (hardware)
            log("screen unavailable: %s" % e)

    # ---------- building the screen ----------
    def _build(self):
        # Colour 0 is transparent: nothing sits under the text, the screen starts black anyway, and transparent
        # pixels are the cheapest ones for displayio to draw.
        self.pal = displayio.Palette(2)
        self.pal[0], self.pal[1] = 0x000000, 0xFFFFFF
        self.pal.make_transparent(0)
        black = displayio.Palette(2)               # opaque black and white: for layers that hide what is under them
        black[0], black[1] = 0x000000, 0xFFFFFF
        self._opaque = black
        ink = displayio.Palette(2)                 # black letters on the error's white band; colour 0 transparent
        ink[0], ink[1] = 0x000000, 0x000000
        ink.make_transparent(0)
        self._ink = ink
        chars = pixfont.F57_CHARS
        self._inv_shift = len(chars)               # a font bitmap keeps each glyph inverted after the plain ones
        small = _Font(chars, 6, 8)
        small_bm = _font_bitmap(chars, 1, 8)
        tall = _Font(chars, 6, 9)                  # the label and the SHIFT mark: an inverted tile is 9 rows tall
        tall_bm = _font_bitmap(chars, 1, 9)
        top = _Font(chars, 6, 4)                   # takeover values are cut at glyph row 4, which lands on y32
        top_bm = _font_bitmap(chars, 0, 4, 0)
        bot = _Font(chars, 6, 3)
        bot_bm = _font_bitmap(chars, 0, 3, 4)
        self.root = displayio.Group()
        self.play = displayio.Group()              # the grid, the strips and the marks; hidden while the boot plays
        self.root.append(self.play)

        # pad grid: 16 tiles, pad 1 bottom left
        self._grid_bm = self._grid_bitmap()
        self._grid = []
        for n in range(16):
            x, y = softscreen.map_xy(n)
            cell = displayio.TileGrid(self._grid_bm, pixel_shader=self.pal, width=1, height=1, tile_width=12,
                                      tile_height=12, x=x, y=y)
            self.play.append(cell)
            self._grid.append(cell)

        # left strip: label (6 x 9 tiles) and note line; right strip: the marks
        self.label = self._text(tall_bm, tall, 6, 6, 9, 0, 0, self.play)
        self.note = self._text(small_bm, small, 6, 6, 8, 0, 10, self.play)
        self.shift_mark = self._text(tall_bm, tall, 1, 6, 9, 122, 0, self.play)
        self.hook_mark = self._text(small_bm, small, 1, 6, 8, 122, 10, self.play)

        # takeover: seven opaque bands, one per page, each holding the pieces of the message that fall inside it
        self._bands = []
        cover = displayio.Bitmap(W, 8, 2)                     # black; one bitmap behind all seven bands
        for b in range(len(BAND_Y) - 1):
            g = displayio.Group()
            g.append(displayio.TileGrid(cover, pixel_shader=self._opaque, x=0, y=BAND_Y[b]))
            g.hidden = True
            self.root.append(g)
            self._bands.append(g)
        band = self._bands
        white8, white4 = _solid(W, 8), _solid(W, 4)            # an error's white band, y4 to y43
        self._inv = [self._tile(white4, 0, 4, band[0])]
        for b in range(1, 5):
            self._inv.append(self._tile(white8, 0, BAND_Y[b], band[b]))
        self._inv.append(self._tile(white4, 0, 40, band[5]))
        self.take_label = self._text(small_bm, small, 10, 6, 8, 0, 8, band[1])
        self._scan = self._tile(_solid(W, 1), 0, 15, band[1])  # SAVED's glitch scanline
        self._values = {}
        big = _Font(chars, 6 * BIG, 1)
        pieces = []
        for y0, y1 in BIG_CUTS:                                # the big value: one TextGrid per page it crosses
            tiles = displayio.TileGrid(_big_font_bitmap(chars, y0, y1), pixel_shader=self.pal, width=V.BIG_COLS,
                                       height=1, tile_width=6 * BIG, tile_height=y1 - y0, x=0, y=y0)
            tiles.hidden = True
            band[y0 // 8].append(tiles)
            pieces.append((tiles, TextGrid(tiles, big, V.BIG_COLS)))
        self._values[BIG] = tuple(pieces)
        self._values[2] = (self._scaled(top_bm, top, V.TAKE_COLS, 6, 4, 2, 24, band[3]),   # cut at y32 already
                           self._scaled(bot_bm, bot, V.TAKE_COLS, 6, 3, 2, 32, band[4]))
        self._arrow = (self._scaled(top_bm, top, 1, 6, 4, 2, 24, band[3]),
                       self._scaled(bot_bm, bot, 1, 6, 3, 2, 32, band[4]))
        frame = softscreen.new_frame()                        # the save bar's outline, cut at y32 like the text
        softscreen.rect_outline(frame, 0, 0, 100, 12)
        out_top, out_bot = displayio.Bitmap(100, 8, 2), displayio.Bitmap(100, 4, 2)
        _copy(frame, out_top, 0, 0, 0, 0, 100, 8)
        _copy(frame, out_bot, 0, 0, 0, 8, 100, 4)
        self._bar_fill = (displayio.Bitmap(96, 6, 2), displayio.Bitmap(96, 2, 2))
        self._bar_parts = [self._tile(out_top, 14, 24, band[3]), self._tile(out_bot, 14, 32, band[4]),
                           self._tile(self._bar_fill[0], 16, 26, band[3]), self._tile(self._bar_fill[1], 16, 32, band[4])]
        # the keys _put() remembers each piece by, made once: formatting strings on every send costs real time
        self._inv_keys = ["inv%d" % i for i in range(len(self._inv))]
        self._bar_keys = ["bar%d" % i for i in range(len(self._bar_parts))]
        self._value_parts = [(s, self._values[s], [("v%d%d.hidden" % (s, i), "v%d%d.x" % (s, i), "v%d%d.shader" % (s, i))
                                                   for i in range(len(self._values[s]))]) for s in (BIG, 2)]
        self._arrow_keys = [("a%d.hidden" % i, "a%d.x" % i, "a%d.shader" % i) for i in range(len(self._arrow))]
        for part in self._inv + self._bar_parts + [self._scan]:
            part.hidden = True

        # step row: its own group, above the bands, so the boot can drop the rule into it before the play screen shows
        self.row_group = displayio.Group()
        self._row_bm = displayio.Bitmap(6 * 3, 6, 2)          # tiles: empty step, step with hits, playhead
        frame = softscreen.new_frame()
        for i, flags in enumerate((0, V.ON, V.HEAD)):
            softscreen.row_cell(frame, i, flags, 0)
        for i in range(3):
            _copy(frame, self._row_bm, 6 * i, 0, 1 + 8 * i, 0, 6, 6)
        self._row = []
        for k in range(16):
            cell = displayio.TileGrid(self._row_bm, pixel_shader=self.pal, width=1, height=1, tile_width=6,
                                      tile_height=6, x=1 + 8 * k, y=softscreen.ROW_Y)
            self.row_group.append(cell)
            self._row.append(cell)
        self.root.append(self.row_group)

        # boot dither: 16 x 8 tiles of 5 Bayer levels, black where hidden. Only shown during the boot.
        self._dither_bm = self._dither_bitmap()
        self.overlay = displayio.TileGrid(self._dither_bm, pixel_shader=self._dither_palette(), width=16, height=8,
                                          tile_width=8, tile_height=8)
        self.overlay.hidden = True
        self.root.append(self.overlay)

    def _tile(self, bitmap, x, y, parent):
        t = displayio.TileGrid(bitmap, pixel_shader=self.pal, x=x, y=y)
        parent.append(t)
        return t

    def _text(self, bitmap, font, cols, tw, th, x, y, parent):
        tiles = displayio.TileGrid(bitmap, pixel_shader=self.pal, width=cols, height=1, tile_width=tw, tile_height=th,
                                   x=x, y=y)
        parent.append(tiles)
        return TextGrid(tiles, font, cols)

    def _scaled(self, bitmap, font, cols, tw, th, scale, y, parent):
        """A line of text drawn `scale` times bigger, in its own group so it can move as one. (group, TextGrid)."""
        g = displayio.Group(x=0, y=y, scale=scale)
        tiles = displayio.TileGrid(bitmap, pixel_shader=self.pal, width=cols, height=1, tile_width=tw, tile_height=th)
        g.append(tiles)
        g.hidden = True
        parent.append(g)
        return g, TextGrid(tiles, font, cols)

    def _grid_bitmap(self):
        """Every pad tile code, then the solid tile faded at Bayer 4, 8 and 12 for each of the four places a pad can
        sit on the 4 x 4 Bayer pattern (x mod 4 is 1 or 3, y mod 4 is 0 or 2), so a fade matches the reference."""
        codes = V.GRID_CODES
        count = len(codes) + 4 * FADE_TILES
        bm = displayio.Bitmap(12 * count, 12, 2)
        for i, code in enumerate(codes):
            frame = softscreen.new_frame()
            softscreen.pad_tile(frame, 0, 0, code)
            _copy(frame, bm, 12 * i, 0, 0, 0, 12, 12)
        for phase in range(4):
            ox, oy = (1, 3)[phase & 1], (0, 2)[phase >> 1]
            for level in range(1, FADE_TILES + 1):
                frame = softscreen.new_frame()
                softscreen.pad_tile(frame, ox, oy, "S", level)
                _copy(frame, bm, 12 * self._fade_index(phase, level), 0, ox, oy, 12, 12)
        return bm

    @staticmethod
    def _fade_index(phase, level):
        return len(V.GRID_CODES) + phase * FADE_TILES + level - 1

    @staticmethod
    def _phase(n):
        x, y = softscreen.map_xy(n)
        return (1 if x & 3 == 3 else 0) + (2 if y & 3 == 2 else 0)

    def _dither_bitmap(self):
        bm = displayio.Bitmap(8 * 5, 8, 2)
        for level in range(5):
            for y in range(8):
                for x in range(8):
                    bm[8 * level + x, y] = 1 if BAYER[y & 3][x & 3] < level * 4 else 0
        return bm

    def _dither_palette(self):
        pal = displayio.Palette(2)                 # colour 0 transparent, colour 1 opaque black: the hidden pixels
        pal[0], pal[1] = 0x000000, 0x000000
        pal.make_transparent(0)
        return pal

    # ---------- the play screen ----------
    def show(self, view):
        """The View to show. Nothing is drawn or sent until refresh()."""
        if not self.ok:
            return
        if view != self._target:
            self._target = view
            self.dirty = True

    @property
    def fading(self):
        """True while a hit on the home grid still has fade frames to show."""
        return any(t is not None and f < FADE_TILES for t, f in zip(self._hit_at, self._fade))

    @property
    def fades_only(self):
        """True when the only thing left to send is hit fades: cheap, so the loop may send them between steps."""
        return self.fading and self._target is not None and self._target is self._sent_for

    def hit(self, pads):
        """These pads were just hit. A tile that is already solid (a hit on the step before) starts its fade again."""
        if not self.ok or self._boot is not None or len(self._rehit) > 32:
            return                                    # nothing will send them: the list must not grow
        self._rehit.extend(pads)
        self.dirty = True

    def _plan(self, old, target, budget):
        """V.plan, made once per (shown, target) pair: send_ms() and the send that follows share it."""
        p = self._planned
        if p is not None and p[0] is old and p[1] is target:
            return p[2]
        result = V.plan(old, target, budget)
        self._planned = (old, target, result)
        return result

    def send_ms(self):
        """What the next refresh() will really cost in ms, or 0 if nothing waits. The plan's own estimate (the wire
        and the Python part), times how much longer recent sends really took: on the box the audio refills that run
        while the screen waits on the bus can make a send take twice its plan."""
        if not (self.ok and self.dirty):
            return 0
        if self._boot is not None:
            return V.TAKE_MS * self._slow
        old, target = self._shown, self._target
        if target is None:
            return 0
        if target is self._sent_for and old is not None:
            ms = V.REFRESH_BUDGET_MS                  # only fades are left: they stop at the budget
        else:
            send, _ = self._plan(old, target, V.REFRESH_BUDGET_MS - V.SEND_PYTHON_MS)
            ms = sum(a[2] for a in send) + V.SEND_PYTHON_MS
            if self.fading:
                ms = max(ms, V.REFRESH_BUDGET_MS)     # what is left of the budget goes to fades
        return ms * self._slow

    def _learn(self, planned_ms, started_ns):
        """After a send: remember how much longer than planned it took. The worst recent one counts, fading slowly."""
        if planned_ms < 4:
            return
        took = (_now_ns() - started_ns) / 1000000
        self._slow = min(SLOW_MAX, max(1.0, took / planned_ms, self._slow * SLOW_DECAY))

    def refresh(self, now=None):
        """Send as much of the change as fits the 12 ms budget. Stops the main loop while it is sent.
        now (ms) ages the hit fades; without it they stay solid."""
        if not (self.ok and self.dirty):
            return
        self._send(V.REFRESH_BUDGET_MS, now)

    def force(self):
        """Send everything that changed, whatever it costs. For when the loop is about to stop for a while (the mic)."""
        if self.ok:
            self._send(None, None)

    def _send_boot(self):
        """The boot animation draws into its own layers (splash_frame, boot_stage). auto_refresh is off, so nothing reaches
        the glass until this sends the whole screen (~45-50 ms). The play screen is not drawn until the boot hands off."""
        self.dirty = False
        try:
            self.dev.refresh(target_frames_per_second=None)
        except Exception as e:  # noqa: BLE001 (hardware: a loose screen must not stop the beat)
            self.ok = False
            self._log("screen stopped: %s" % e)

    def _send(self, budget, now):
        if self._boot is not None:
            self._send_boot()
            return
        target = self._target
        if target is None:
            self.dirty = False
            return
        old = self._shown
        if target is self._sent_for and old is not None:
            # Nothing new to plan: only hit fades (and a boot layer that changed) are left. Planning costs ~4 ms on the box.
            try:
                faded = self._age_fades(old, now, budget)
                if faded or self._redraw:
                    self._redraw = False
                    self.dev.refresh(target_frames_per_second=None)
                self.dirty = self.fading and old.get("take") is None   # under a takeover the fades wait
            except Exception as e:  # noqa: BLE001 (hardware)
                self.ok = False
                self._log("screen stopped: %s" % e)
            return
        started = _now_ns()
        try:
            if budget is None:
                send, later = V.areas(old, target, True), []
            else:
                budget = budget - V.SEND_PYTHON_MS          # the model counts the wire; this leaves room for Python
                send, later = self._plan(old, target, budget)
            for _, key, _ in send:
                self._apply(key, target, now)
            shown = self._shown = V.merge(old, target, send)       # what the TileGrids hold now
            spent = sum(a[2] for a in send)
            faded = self._age_fades(shown, now, None if budget is None else budget - spent)
            pending = bool(later) or "bands" in shown                       # "bands": a wipe is half done
            self._sent_for = None if pending else target
            self.dirty = pending or self.fading
            if send or faded or self._redraw:
                self._redraw = False
                self.dev.refresh(target_frames_per_second=None)
                if budget is not None:                     # fades fill what is left of the budget
                    self._learn((max(spent, budget) if faded else spent) + V.SEND_PYTHON_MS, started)
        except Exception as e:  # noqa: BLE001 (hardware: a loose screen must not stop the beat)
            self.ok = False
            self._log("screen stopped: %s" % e)

    def _age_fades(self, shown, now, room):
        """Move each solid hit tile on to the fade level its age asks for, while there is room in the budget.
        Fades are the first thing dropped: a tile that gets no room just stays solid a little longer."""
        rehit, self._rehit = self._rehit, []
        if now is None or shown.get("take") is not None:
            return False
        # A screen still being drawn from blank has no label yet. Its hit tiles may already be out: let them fade.
        sent = False
        if shown["label"] is not None and not V.fades(shown):
            for n in range(16):                       # a mode took the grid over: a hit's fade is over, the tile is plain
                if self._hit_at[n] is not None:
                    if self._fade[n]:
                        self._grid[n][0] = V.GRID_CODES.index(shown["grid"][n])
                        sent = True
                    self._hit_at[n] = None
                    self._fade[n] = 0
            return sent
        for n in rehit:
            if shown["grid"][n] != "S":
                continue
            was = self._fade[n]
            self._hit_at[n] = now                     # the new hit's time, even if the tile is still solid
            self._fade[n] = 0
            if was:                                   # the tile was dimmed: draw it solid again, and pay for it
                ms = V.TILE_MS[n]
                if room is None or room >= ms:
                    self._grid[n][0] = V.GRID_CODES.index("S")
                    sent = True
                    if room is not None:
                        room -= ms
                else:
                    self._fade[n] = was               # no room now: the dim tile stays until the next send has room
        step = max(1, self.step_ms)
        for n in range(16):
            at = self._hit_at[n]
            if at is None:
                continue
            level = min(FADE_TILES, (now - at) * 4 // step)
            if level <= self._fade[n]:
                continue
            ms = V.TILE_MS[n]
            if room is not None and room < ms:
                continue
            if room is not None:
                room -= ms
            self._fade[n] = level
            self._grid[n][0] = self._fade_index(self._phase(n), level)
            sent = True
        return sent

    def _apply(self, key, v, now):
        """Write one area of the View into the TileGrids."""
        if key.startswith("row."):
            n = int(key[4:])
            f = v["row"][n]
            self._row[n][0] = 2 if f & V.HEAD else (1 if f & V.ON else 0)
        elif key.startswith("grid."):
            n = int(key[5:])
            code = v["grid"][n]
            self._grid[n][0] = V.GRID_CODES.index(code)
            self._fade[n] = 0
            self._hit_at[n] = now if (code == "S" and now is not None and V.fades(v)) else None
        elif key == "label":
            text, style = v["label"][0][:V.LABEL_COLS], v["label"][1]
            text = V.fit(text, V.LABEL_COLS) if style == V.INV or text else ""
            self.label.set(text, self._inv_shift if style == V.INV else 0)
        elif key == "note":
            self.note.set(v["note"][:V.LABEL_COLS])
        elif key == "marks":
            if v["marks"]["shift"]:
                self.shift_mark.set("S", self._inv_shift)
            else:
                self.shift_mark.set(" ")
            self.hook_mark.set("!" if v["marks"]["hook"] else " ")
        elif key == "take":
            if v["take"] is not None:
                self._fill_take(v["take"])
            hide = v["take"] is None
            for g in self._bands:
                if g.hidden != hide:
                    g.hidden = hide
        elif key.startswith("take."):
            b = int(key[5:])
            if v["take"] is not None:
                self._fill_take(v["take"])
                self._bands[b].hidden = False
            else:
                self._bands[b].hidden = True

    def _put(self, key, obj, attr, value):
        """Set obj.attr, but only if it changed: every write marks the layer's whole area to be sent again."""
        if self._take_set.get(key, ()) != value:
            setattr(obj, attr, value)
            self._take_set[key] = value

    def _fill_take(self, take):
        """Write a takeover's text, bar and colours into the band pieces. Shown or hidden band by band by the caller.
        Only what differs from the last takeover is touched: a knob turn changes a digit or two, not the layout."""
        put = self._put
        inv = take["style"] == V.INV
        dx = 2 if take["glitch"] else 0
        lx, scale, vx, vy, ax = softscreen.take_layout(take)
        for part, key in zip(self._inv, self._inv_keys):
            put(key, part, "hidden", not inv)
        shader = self._ink if inv else self.pal    # on the white band the letters are drawn black
        put("label.shader", self.take_label.tiles, "pixel_shader", shader)
        put("label.x", self.take_label.tiles, "x", lx + dx)
        self.take_label.set(take["label"][:10])
        value = take["value"][:10]
        for s, pieces, keys in self._value_parts:
            mine = s == scale and value
            for (group, grid), (k_hidden, k_x, k_shader) in zip(pieces, keys):
                put(k_hidden, group, "hidden", not mine)
                if mine:
                    put(k_x, group, "x", vx + dx)
                    put(k_shader, grid.tiles, "pixel_shader", shader)
                    grid.set(value)
        arrow = take["arrow"]
        for (group, grid), (k_hidden, k_x, k_shader) in zip(self._arrow, self._arrow_keys):
            put(k_hidden, group, "hidden", not arrow)
            if arrow:
                put(k_x, group, "x", ax)
                put(k_shader, grid.tiles, "pixel_shader", shader)
                grid.set(arrow)
        put("scan", self._scan, "hidden", not take["glitch"])
        self._set_bar(take["bar"])

    def _set_bar(self, bar):
        for part, key in zip(self._bar_parts, self._bar_keys):
            self._put(key, part, "hidden", bar is None)
        want = 0 if bar is None else int(96 * min(1.0, max(0.0, bar)) + 0.5)
        have = self._bar
        if want == have:
            return
        lo, hi, colour = (have, want, 1) if want > have else (want, have, 0)
        top, bot = self._bar_fill
        for x in range(lo, hi):                    # only the columns that changed: the bar grows a few each send
            for y in range(6):
                top[x, y] = colour
            bot[x, 0] = colour
            bot[x, 1] = colour
        self._bar = want

    # ---------- boot ----------
    def splash_begin(self, path):
        """Open splash.bin and cover the screen with a full-size picture. Returns (frame_count, ms_per_frame),
        or None if the file is missing or not a splash file (the reason goes to the log; the boot just skips it)."""
        if not self.ok or self._splash is not None:
            return None
        f = None
        try:
            import bitmaptools

            f = open(path, "rb")
            info = bootanim.parse_header(f.read(bootanim.HEADER_BYTES))
            if info is None:
                raise ValueError("not a splash file")
            bitmap = displayio.Bitmap(W, H, 2)
            picture = displayio.TileGrid(bitmap, pixel_shader=self._opaque)       # opaque, so nothing shows through
            self.root.insert(1, picture)                  # above the play screen, below the bands, row and dither
            self.play.hidden = True
            self.row_group.hidden = True
            self._splash = (f, bitmap, picture, bitmaptools, _msb_first(bitmaptools))
            self._boot = (-1,)
            return info
        except Exception as e:  # noqa: BLE001 (hardware: a bad file or a missing module must not stop the boot)
            if f is not None:
                f.close()
            self._log("boot animation skipped: %s" % e)
            return None

    def splash_frame(self, index):
        """Show animation frame `index`. The next refresh() sends the whole screen (~45-50 ms)."""
        if self._splash is None:
            return
        f, bitmap, _, bitmaptools, msb_first = self._splash
        try:
            f.seek(bootanim.frame_offset(index))
            bitmaptools.readinto(bitmap, f, bits_per_pixel=1, reverse_pixels_in_element=msb_first)
            self.dirty = True
        except Exception as e:  # noqa: BLE001 (hardware)
            self._log("boot animation stopped: %s" % e)
            self.splash_end()

    def boot_card(self, text, logo_rows):
        """Draw the team card (the boot text, and the 32 x 32 logo if there is one) into a layer for the boot to show.
        It covers rows 0-50, the part of the screen the card owns; the rule and tagline underneath stay."""
        if not self.ok or self._splash is None:
            return
        try:
            fb = softscreen.new_frame()
            if logo_rows:
                for y, row in enumerate(logo_rows[:32]):
                    for x in range(32):
                        if (row >> (31 - x)) & 1:
                            softscreen.px(fb, 48 + x, y)
            scale, x, y, text = bootanim.card_layout(text, bool(logo_rows))
            softscreen.text57b(fb, text, x, y, scale)
            bm = displayio.Bitmap(W, 51, 2)
            for yy in range(51):
                row = fb[yy]
                for xx in range(W):
                    if row[xx]:
                        bm[xx, yy] = 1
            self._card = displayio.TileGrid(bm, pixel_shader=self._opaque)
            self._card.hidden = True
            self.root.insert(2, self._card)
        except Exception as e:  # noqa: BLE001 (hardware)
            self._log("boot card skipped: %s" % e)
            self._card = None

    def boot_stage(self, st):
        """Show a stage from bootanim.stage(): the dither levels, the card, the rule dropping into the row, the hand-off."""
        if self._splash is None:
            return
        frame, top, tag, card_shown, drop, grid_level, ready = st
        overlay = self.overlay
        overlay.hidden = False
        for ty in range(8):
            if ready:
                level = grid_level if ty < 7 else 0      # the pad grid dithers in above the step row
            else:
                level = top if ty < 6 else (tag if ty == 7 else 0)
            for tx in range(16):
                overlay[tx, ty] = level
        if self._card is not None:
            self._card.hidden = not card_shown
        picture = self._splash[2]
        if drop is not None:
            picture.hidden = True                     # only the rule was left in it; the row cells carry it down
            self._drop(drop)
        if ready:
            self._ready()
        self._redraw = True
        self.dirty = True

    def _drop(self, step):
        """The rule splits into 16 dashes and falls from y51 to the step row's baseline (y63) in four steps."""
        self.row_group.hidden = False
        for cell in self._row:
            cell[0] = 0                               # the empty-step tile: a 6 px line on its bottom row
            cell.y = softscreen.ROW_Y - 12 + (12 * step) // 4 if step < 4 else softscreen.ROW_Y

    def _ready(self):
        for cell in self._row:
            cell.y = softscreen.ROW_Y
        self.play.hidden = False
        self.row_group.hidden = False
        if self._boot is not None:
            self._boot = None                         # from here the play screen is drawn as usual
            self._shown = None                        # everything is drawn again under the dither
            self._sent_for = None

    def splash_end(self):
        if self._splash is None:
            return
        f, _, picture, _, _ = self._splash
        self._splash = None
        self._boot = None
        f.close()
        self.root.remove(picture)
        if self._card is not None:
            self.root.remove(self._card)
            self._card = None
        self.overlay.hidden = True
        self.play.hidden = False
        self.row_group.hidden = False
        for cell in self._row:
            cell.y = softscreen.ROW_Y
        self._shown = None                            # draw the whole play screen
        self._sent_for = None
        self._redraw = True
        self.dirty = True


def _msb_first(bitmaptools):
    """splash.bin stores the leftmost pixel in the top bit of each byte. Whether bitmaptools.readinto needs
    reverse_pixels_in_element to read it that way is not written down clearly, so ask it with one byte."""
    import io

    probe = displayio.Bitmap(8, 1, 2)
    bitmaptools.readinto(probe, io.BytesIO(b"\x80"), bits_per_pixel=1, reverse_pixels_in_element=True)
    return probe[0, 0] == 1
