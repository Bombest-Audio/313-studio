# The 1.3 in OLED (128 x 64, mono): the screens in docs/box-ux.md B. CircuitPython only. UNTESTED ON THE P5 BOARD until
# bring-up: the logic of what to send is in view.py (tested on CPython); this file only moves it into displayio.
# Driver chip: SH1106 with colstart=2, confirmed on the first board with lessons/01_screen. OLED_DRIVER in pins.py.
#
# Every screen update stops the main loop (and audio buffer refills) while it is sent, so this file is built to
# send as little as possible. Measured with lessons/01_screen/probe_screen.py and probe_text.py:
#   - A full redraw takes ~45-50 ms. Only changed areas are sent, and their cost grows with their size.
#   - The SH1106 is sent 8-row "pages". Everything here sits inside as few pages as it can.
#   - Text uses TextGrid (one tile per character), not Label: a changed digit costs ~2 ms instead of ~12 ms.
#   - The map and the step strip are 16 TileGrids each, so one changed cell sends one 8 x 8 area.
#   - auto_refresh is off. The engine calls refresh() right after a step fires, the moment furthest from the next step.
#   - show() only records the View the engine wants. refresh() sends what view.plan() says fits in the budget
#     (12 ms) and leaves the rest for the next refresh, so no send while the beat plays gets long.
import displayio
from . import bootanim, pixfont, softscreen
from . import pins as P
from . import view as V
from .textgrid import TextGrid

W, H = 128, 64
INV = 0x100                      # add to a character's code to ask the font for its inverted tile
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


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
            return None
        return _Glyph(i + (self._n if inverted else 0))


def _font_bitmap(chars, row0, height):
    """One bitmap of every glyph, then every glyph inverted, in tiles 6 wide and `height` tall. row0: the tile row the
    glyph's first row lands on (1 for 6 x 8 tiles, 0 for the 6 x 7 tiles of the big line)."""
    n = len(chars)
    bm = displayio.Bitmap(6 * n * 2, height, 2)
    for i, ch in enumerate(chars):
        rows = pixfont.glyph57(ch)
        for y in range(height):
            gy = y - row0
            line = rows[gy] if 0 <= gy < 7 else None
            for x in range(6):
                lit = line is not None and x < 5 and line[x] == "#"
                bm[6 * i + x, y] = 1 if lit else 0
                bm[6 * (n + i) + x, y] = 0 if lit else 1
    return bm


class Display:
    def __init__(self, i2c, log):
        self.ok = False
        self.dirty = False                 # something changed that refresh() hasn't sent yet
        self._log = log
        self._splash = None                # the open splash.bin, the bitmap and the picture on top while the boot plays
        self._shown = None                 # the View the TileGrids hold now
        self._target = None                # the View the engine wants
        self._bands = 0                    # help-sheet bands showing, 0 to 3
        self._boot = None                  # the last boot stage shown
        self._card = None                  # the team card layer while the boot plays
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
        chars = pixfont.F57_CHARS
        small = _Font(chars, 6, 8)
        big = _Font(chars, 6, 7)
        small_bm = _font_bitmap(chars, 1, 8)
        big_bm = _font_bitmap(chars, 0, 7)
        self.root = displayio.Group()
        self.play = displayio.Group()              # the play screen, hidden while the boot owns the screen
        self.root.append(self.play)

        # header: chip, status, flags, transport
        self._chip_bm = self._chip_bitmap()
        self._chip_index = dict((c, i) for i, c in enumerate(V.CHIPS))
        self.chip = displayio.TileGrid(self._chip_bm, pixel_shader=self.pal, width=1, height=1, tile_width=46, tile_height=9)
        self.play.append(self.chip)
        self.status = self._grid(small_bm, small, 10, 6, 8, 48, 0)
        self.flags = self._grid(small_bm, small, 2, 6, 8, 108, 0)
        self._transport_bm = self._transport_bitmap()
        self.transport = displayio.TileGrid(self._transport_bm, pixel_shader=self.pal, width=1, height=1, tile_width=6, tile_height=8, x=122, y=0)
        self.play.append(self.transport)

        # big line: F57B at scale 2 (10 columns of 12 x 14), and the rule under it
        self.big_group = displayio.Group(x=4, y=9, scale=2)
        tiles = displayio.TileGrid(big_bm, pixel_shader=self.pal, width=10, height=1, tile_width=6, tile_height=7)
        self.big_group.append(tiles)
        self.play.append(self.big_group)
        self.big = TextGrid(tiles, big, 10)
        rule = displayio.Bitmap(W, 1, 2)
        for x in range(W):
            rule[x, 0] = 1
        self.play.append(displayio.TileGrid(rule, pixel_shader=self.pal, x=0, y=23))

        # pad map: 16 cells, pad 1 bottom left
        self._map_bm = self._map_bitmap()
        self._map = []
        for n in range(16):
            x, y = softscreen.map_xy(n)
            cell = displayio.TileGrid(self._map_bm, pixel_shader=self.pal, width=1, height=1, tile_width=8, tile_height=8, x=x - 0, y=y)
            self.play.append(cell)
            self._map.append(cell)

        # info lines A to D
        self.lines = [self._grid(small_bm, small, 14, 6, 8, 40, 24 + 8 * i) for i in range(4)]

        # help sheet: three opaque bands, each with its lines of text
        self._sheet = []
        for b in range(3):
            y0, y1 = softscreen.BAND_Y[b]
            g = displayio.Group()
            bg = displayio.Bitmap(W, y1 - y0, 2)           # all colour 0: opaque black
            g.append(displayio.TileGrid(bg, pixel_shader=self._opaque, x=0, y=y0))
            for i in range(5):
                if softscreen.SHEET_BAND[i] == b:
                    grid = self._grid(small_bm, small, 21, 6, 8, 1, softscreen.SHEET_Y[i], g)
                    grid.set(V.SHEET[i])
            g.hidden = True
            self.play.append(g)
            self._sheet.append(g)

        # step strip: its own group, so the boot can drop the rule into it before the play screen shows
        self.strip_group = displayio.Group()
        self._strip_bm = self._strip_bitmap()
        self._strip_index = dict((k, i) for i, k in enumerate(V.STRIP_KEYS))
        self._strip = []
        for s in range(16):
            cell = displayio.TileGrid(self._strip_bm, pixel_shader=self.pal, width=1, height=1, tile_width=8, tile_height=8, x=8 * s, y=56)
            cell[0] = self._strip_index[(0, False)]
            self.strip_group.append(cell)
            self._strip.append(cell)
        self.root.append(self.strip_group)
        self.play.hidden = False

        # boot dither: 16 x 8 tiles of 5 Bayer levels, black where hidden. Only shown during the boot.
        self._dither_bm = self._dither_bitmap()
        self.overlay = displayio.TileGrid(self._dither_bm, pixel_shader=self._dither_palette(), width=16, height=8, tile_width=8, tile_height=8)
        self.overlay.hidden = True
        self.root.append(self.overlay)

    def _grid(self, bitmap, font, cols, tw, th, x, y, parent=None):
        tiles = displayio.TileGrid(bitmap, pixel_shader=self.pal, width=cols, height=1, tile_width=tw, tile_height=th, x=x, y=y)
        (parent or self.play).append(tiles)
        return TextGrid(tiles, font, cols)

    def _chip_bitmap(self):
        bm = displayio.Bitmap(46 * len(V.CHIPS), 9, 2)
        for i, (text, kind) in enumerate(V.CHIPS):
            fb = softscreen.new_frame()
            softscreen.draw_chip(fb, text, kind)
            for y in range(9):
                row = fb[y]
                for x in range(46):
                    bm[46 * i + x, y] = row[x]
        return bm

    def _transport_bitmap(self):
        bm = displayio.Bitmap(6 * 4, 8, 2)
        for i, (icon, inv) in enumerate(((pixfont.STOP, False), (pixfont.PLAY, False), (pixfont.REC, False), (pixfont.PLAY, True))):
            rows = pixfont.glyph57(icon)
            for y in range(8):
                for x in range(6):
                    lit = 1 <= y <= 7 and x < 5 and rows[y - 1][x] == "#"
                    bm[6 * i + x, y] = (0 if lit else 1) if inv else (1 if lit else 0)
        return bm

    def _map_bitmap(self):
        bm = displayio.Bitmap(8 * len(V.MAP_CODES), 8, 2)
        for i, code in enumerate(V.MAP_CODES):
            fb = softscreen.new_frame()
            softscreen.map_tile(fb, 0, 0, code)
            for y in range(8):
                for x in range(8):
                    bm[8 * i + x, y] = fb[y][x]
        return bm

    def _strip_bitmap(self):
        bm = displayio.Bitmap(8 * len(V.STRIP_KEYS), 8, 2)
        for i, (flags, beat) in enumerate(V.STRIP_KEYS):
            fb = softscreen.new_frame()
            softscreen.strip_tile(fb, 0, 0, flags, beat)
            for y in range(8):
                for x in range(8):
                    bm[8 * i + x, y] = fb[y][x]
        return bm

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

    def refresh(self):
        """Send as much of the change as fits the 12 ms budget. Stops the main loop while it is sent."""
        if not (self.ok and self.dirty):
            return
        self._send(V.REFRESH_BUDGET_MS)

    def force(self):
        """Send everything that changed, whatever it costs. For when the loop is about to stop for a while (the mic)."""
        if self.ok:
            self._send(None)

    def _send(self, budget):
        target = self._target
        if target is None or self._boot is not None:
            self.dirty = False
            return
        old = self._shown
        try:
            if budget is None:
                now = V.areas(old, target)
                later = []
            else:
                now, later = V.plan(old, target, budget)
            for _, key, _ in now:
                self._apply(key, target)
            if later or self._bands_pending(target):
                self.dirty = True                  # the rest goes out on the next refresh
            else:
                self.dirty = False
            self._record(old, target, now)
            if now:
                self.dev.refresh(target_frames_per_second=None)
        except Exception as e:  # noqa: BLE001 (hardware: a loose screen must not stop the beat)
            self.ok = False
            self._log("screen stopped: %s" % e)

    def _record(self, old, target, applied):
        """Remember what the TileGrids hold now: the old View with the applied parts taken from the target."""
        if old is None:
            old = {"chip": None, "status": "", "shift": None, "hook": None, "transport": None, "big": "", "bigStyle": None,
                   "bar": None, "glitch": None, "lines": ["", "", "", ""], "map": " " * 16, "strip": [None] * 16,
                   "sheet": False}
        shown = dict(old)
        shown["lines"] = list(old["lines"])
        shown["strip"] = list(old["strip"])
        mp = list(old["map"])
        for _, key, _ in applied:
            if key == "chip":
                shown["chip"] = target["chip"]
            elif key == "status":
                shown["status"] = target["status"]
            elif key == "flags":
                shown["shift"], shown["hook"] = target["shift"], target["hook"]
            elif key == "transport":
                shown["transport"] = target["transport"]
            elif key == "big":
                for k in ("big", "bigStyle", "bar", "glitch"):
                    shown[k] = target[k]
            elif key == "sheet":
                if not self._bands_pending(target):       # the wipe has reached its end
                    shown["sheet"] = target["sheet"]
            elif key.startswith("line."):
                i = int(key[5:])
                shown["lines"][i] = target["lines"][i]
            elif key.startswith("map."):
                n = int(key[4:])
                mp[n] = target["map"][n]
            elif key.startswith("strip."):
                n = int(key[6:])
                shown["strip"][n] = target["strip"][n]
        shown["map"] = "".join(mp)
        self._shown = shown

    def _bands_pending(self, target):
        want = 3 if target["sheet"] else 0
        return self._bands != want

    def _apply(self, key, v):
        """Write one area of the View into the TileGrids."""
        if key == "chip":
            self.chip[0] = self._chip_index[tuple(v["chip"])]
        elif key == "status":
            self.status.set(v["status"])
        elif key == "flags":
            self.flags.set((chr(INV + ord("S")) if v["shift"] else " ") + ("!" if v["hook"] else " "))
        elif key == "transport":
            self.transport[0] = ("stop", "play", "rec", "playinv").index(v["transport"])
        elif key == "big":
            self._apply_big(v)
        elif key.startswith("line."):
            i = int(key[5:])
            self.lines[i].set(v["lines"][i])
        elif key.startswith("map."):
            n = int(key[4:])
            self._map[n][0] = V.MAP_CODES.index(v["map"][n])
        elif key.startswith("strip."):
            n = int(key[6:])
            self._strip[n][0] = self._strip_index[V.strip_key(v["strip"][n], n % 4 == 0)]
        elif key == "sheet":
            self._step_sheet(v["sheet"])

    def _apply_big(self, v):
        text = v["big"][:10] + " " * (10 - len(v["big"][:10]))
        style = v["bigStyle"]
        if style == "inv":
            text = "".join(chr(INV + ord(c)) for c in text)
        elif style == "bar":
            filled = int(round(v["bar"] * 10))
            text = "".join(chr(INV + ord(c)) if i < filled else c for i, c in enumerate(text))
        self.big.set(text)
        self.big_group.x = 6 if v["glitch"] else 4

    def _step_sheet(self, want):
        """The help sheet wipes in or out one band per refresh. Each call moves one band; refresh() calls again."""
        if want and self._bands < 3:
            self._sheet[self._bands].hidden = False
            self._bands += 1
        elif not want and self._bands > 0:
            self._bands -= 1
            self._sheet[self._bands].hidden = True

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
            self.root.insert(1, picture)                  # above the play screen, below the strip and the dither
            self.play.hidden = True
            self.strip_group.hidden = True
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
        """Show a stage from bootanim.stage(): the dither levels, the card, the rule dropping into the strip, the hand-off."""
        if self._splash is None:
            return
        frame, top, tag, card_shown, drop, glitch, ready = st
        grid = self.overlay
        grid.hidden = False
        for ty in range(8):
            level = top if ty < 6 else (tag if ty == 7 else 0)
            for tx in range(16):
                grid[tx, ty] = level
        if self._card is not None:
            self._card.hidden = not card_shown
        picture = self._splash[2]
        if drop is not None:
            picture.hidden = True                     # only the rule was left in it; the strip tiles carry it down
            self._drop(drop)
        if ready:
            self._ready(glitch)
        self.dirty = True

    def _drop(self, step):
        """The rule splits into 16 dashes and falls from y51 to the strip's baseline in four steps."""
        self.strip_group.hidden = False
        dash = self._strip_index[(0, False)]          # the baseline tile: one row of 6 px at the bottom of the cell
        for cell in self._strip:
            cell[0] = dash
            cell.y = 44 + (12 * step) // 4 if step < 4 else 56

    def _ready(self, glitch):
        for cell in self._strip:
            cell.y = 56
        self.overlay.hidden = True
        self.play.hidden = False
        self.strip_group.hidden = False
        self.chip.x = glitch                          # the chip glitches in for two frames
        if self._boot is not None:
            self._boot = None                         # from here the play screen is drawn as usual
            self._shown = None                        # everything is drawn again under the finished boot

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
        self.strip_group.hidden = False
        for cell in self._strip:
            cell.y = 56
        self.chip.x = 0
        self._shown = None                            # draw the whole play screen
        self.dirty = True


def _msb_first(bitmaptools):
    """splash.bin stores the leftmost pixel in the top bit of each byte. Whether bitmaptools.readinto needs
    reverse_pixels_in_element to read it that way is not written down clearly, so ask it with one byte."""
    import io

    probe = displayio.Bitmap(8, 1, 2)
    bitmaptools.readinto(probe, io.BytesIO(b"\x80"), bits_per_pixel=1, reverse_pixels_in_element=True)
    return probe[0, 0] == 1
