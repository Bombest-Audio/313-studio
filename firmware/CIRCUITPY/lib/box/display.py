# The 1.3 in OLED (128 x 64, mono). Three rows: status line, big text, the 16 steps. CircuitPython only.
# Driver chip: SH1106 with colstart=2, confirmed on the first board with lessons/01_screen. OLED_DRIVER in pins.py.
#
# Every screen update stops the main loop (and audio buffer refills) while it is sent, so this file is built to
# send as little as possible. Measured with lessons/01_screen/probe_screen.py and probe_text.py:
#   - A full redraw takes ~45-50 ms. Only changed areas are sent, and their cost grows with their size.
#   - The SH1106 is sent 8-row "pages". Everything here sits inside as few pages as it can.
#   - Text uses TextGrid (one tile per character), not Label: a changed digit costs ~2 ms instead of ~12 ms.
#   - Each step cell is its own TileGrid, so moving the playhead from cell 15 to 0 sends two small areas,
#     not one strip the width of the screen.
#   - auto_refresh is off. The engine calls refresh() right after a step fires, the moment furthest from the
#     next step. An explicit refresh also lets audio buffer refills run between pages; auto_refresh doesn't.
import displayio
from . import pins as P
from .textgrid import TextGrid

W, H = 128, 64
CELL = W // 16            # 8 px per step cell
TOP_Y = 0                 # status line: rows 0-11, pages 0-1
BIG_Y = 16                # big text at scale 2: rows 16-39, pages 2-4
STEP_Y = H - 7            # step cells: rows 57-62, all inside page 7
TOP_COLS = 21             # 21 x 6 px = 126
BIG_COLS = 10             # 10 x 12 px = 120


class Display:
    def __init__(self, i2c, log):
        self.ok = False
        self.dirty = False                 # something changed that refresh() hasn't sent yet
        self.logo = None
        self._log = log
        self._cells = [None] * 16          # what each step cell shows now, so only changed cells are touched
        self._last_steps = None            # the last steps_on and playhead passed to show()
        self._last_head = None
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
            import terminalio

            font = terminalio.FONT
            # Colour 0 is transparent: nothing sits under the text, the screen starts black anyway, and
            # transparent pixels are the cheapest ones for displayio to draw.
            self.pal = displayio.Palette(2)
            self.pal[0], self.pal[1] = 0x000000, 0xFFFFFF
            self.pal.make_transparent(0)
            self.group = displayio.Group()
            self.top = self._text(font, TOP_COLS, 0, TOP_Y, 1)
            self.big = self._text(font, BIG_COLS, 0, BIG_Y, 2)
            # Two 8 x 6 tiles: 0 = unlit (just a bottom line), 1 = lit (a solid block). 1 px gap each side.
            tiles = displayio.Bitmap(CELL * 2, 6, 2)
            for x in range(1, CELL - 1):
                tiles[x, 5] = 1
                for y in range(6):
                    tiles[CELL + x, y] = 1
            self._steps = []
            for s in range(16):
                cell = displayio.TileGrid(tiles, pixel_shader=self.pal, width=1, height=1,
                                          tile_width=CELL, tile_height=6, x=s * CELL, y=STEP_Y)
                self.group.append(cell)
                self._steps.append(cell)
            self.dev.root_group = self.group
            self.dirty = True
            self.ok = True
        except Exception as e:  # noqa: BLE001 (hardware)
            log("screen unavailable: %s" % e)

    def _text(self, font, cols, x, y, scale):
        w, h = font.get_bounding_box()[:2]
        tiles = displayio.TileGrid(font.bitmap, pixel_shader=self.pal, width=cols, height=1,
                                   tile_width=w, tile_height=h)
        group = displayio.Group(x=x, y=y, scale=scale)
        group.append(tiles)
        self.group.append(group)
        return TextGrid(tiles, font, cols)

    def show(self, top, big, steps_on, playhead):
        """steps_on: 16 bools for the selected sound; playhead: current step or -1.
        Only changes what is drawn. Nothing is sent to the screen until refresh()."""
        if not self.ok:
            return
        changed = self.top.set(top)
        if self.big.set(big):
            changed = True
        if steps_on != self._last_steps or playhead != self._last_head:   # list compare runs in C: cheap
            self._last_steps = list(steps_on)
            self._last_head = playhead
            cells = self._cells
            for s in range(16):
                lit = bool(steps_on[s] or s == playhead)
                if cells[s] != lit:
                    cells[s] = lit
                    self._steps[s][0] = 1 if lit else 0
                    changed = True
        if changed:
            self.dirty = True

    def refresh(self):
        """Send what changed. Stops the main loop for as long as it takes (~1-3 ms for a digit or a step cell)."""
        if not (self.ok and self.dirty):
            return
        self.dirty = False
        try:
            self.dev.refresh(target_frames_per_second=None)
        except Exception as e:  # noqa: BLE001 (hardware: a loose screen must not stop the beat)
            self.ok = False
            self._log("screen stopped: %s" % e)

    def show_logo(self, rows):
        """Draw the team's 32x32 logo in the middle of the screen. rows: 32 ints, the top bit is the left pixel."""
        if not self.ok:
            return
        bitmap = displayio.Bitmap(32, 32, 2)
        for y, row in enumerate(rows):
            for x in range(32):
                bitmap[x, y] = (row >> (31 - x)) & 1
        pal = displayio.Palette(2)                 # opaque black, so the logo hides the text under it
        pal[0], pal[1] = 0x000000, 0xFFFFFF
        self.logo = displayio.TileGrid(bitmap, pixel_shader=pal, x=(W - 32) // 2, y=(H - 32) // 2)
        self.group.append(self.logo)
        self.dirty = True

    def hide_logo(self):
        if self.ok and self.logo is not None:
            self.group.remove(self.logo)
            self.logo = None
            self.dirty = True
