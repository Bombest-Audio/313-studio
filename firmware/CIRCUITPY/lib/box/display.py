# The 1.3 in OLED (128 x 64, mono). Three rows: status line, big text, the 16 steps. CircuitPython only.
# Driver chip: SH1106 with colstart=2, confirmed on the first board with lessons/01_screen. OLED_DRIVER in pins.py.
import displayio
from . import pins as P

W, H = 128, 64


class Display:
    def __init__(self, i2c, log):
        self.ok = False
        self._last = None
        self._cells = [None] * 16          # what each step cell shows now, so only changed cells are redrawn
        try:
            displayio.release_displays()
            try:
                from i2cdisplaybus import I2CDisplayBus                      # CircuitPython 10
                bus = I2CDisplayBus(i2c, device_address=P.I2C_BUILT_IN["OLED"])
            except ImportError:
                bus = displayio.I2CDisplay(i2c, device_address=P.I2C_BUILT_IN["OLED"])   # 9.x
            if getattr(P, "OLED_DRIVER", "SH1106") == "SSD1306":
                from adafruit_displayio_ssd1306 import SSD1306
                self.dev = SSD1306(bus, width=W, height=H)
            else:
                from adafruit_displayio_sh1106 import SH1106
                self.dev = SH1106(bus, width=W, height=H, colstart=2)
            from adafruit_display_text import label
            import terminalio
            self.group = displayio.Group()
            self.top = label.Label(terminalio.FONT, text="", color=0xFFFFFF, x=0, y=5)
            self.big = label.Label(terminalio.FONT, text="", color=0xFFFFFF, x=0, y=28, scale=2)
            self.steps = displayio.Bitmap(W, 6, 2)
            pal = displayio.Palette(2)
            pal[0], pal[1] = 0x000000, 0xFFFFFF
            self.group.append(self.top)
            self.group.append(self.big)
            self.group.append(displayio.TileGrid(self.steps, pixel_shader=pal, x=0, y=H - 7))
            self.dev.root_group = self.group
            self.ok = True
        except Exception as e:  # noqa: BLE001 (hardware)
            log("screen unavailable: %s" % e)

    def show(self, top, big, steps_on, playhead):
        """steps_on: 16 bools for the selected sound; playhead: current step or -1."""
        if not self.ok:
            return
        key = (top, big, tuple(steps_on), playhead)
        if key == self._last:
            return
        self._last = key
        if self.top.text != top[:21]:
            self.top.text = top[:21]
        if self.big.text != big[:10]:
            self.big.text = big[:10]
        cell = W // 16
        for s in range(16):
            lit = bool(steps_on[s] or s == playhead)
            if self._cells[s] == lit:
                continue
            self._cells[s] = lit
            x0, x1 = s * cell + 1, s * cell + cell - 1      # lit: a solid block; unlit: just its bottom line
            for x in range(x0, x1):
                for y in range(6):
                    self.steps[x, y] = 1 if (lit or y == 5) else 0

    def show_logo(self, rows):
        """Draw the team's 32x32 logo in the middle of the screen. rows: 32 ints, the top bit is the left pixel."""
        if not self.ok:
            return
        bitmap = displayio.Bitmap(32, 32, 2)
        for y, row in enumerate(rows):
            for x in range(32):
                bitmap[x, y] = (row >> (31 - x)) & 1
        pal = displayio.Palette(2)
        pal[0], pal[1] = 0x000000, 0xFFFFFF
        self.logo = displayio.TileGrid(bitmap, pixel_shader=pal, x=(W - 32) // 2, y=(H - 32) // 2)
        self.group.append(self.logo)
        self._last = None

    def hide_logo(self):
        if self.ok and getattr(self, "logo", None) is not None:
            self.group.remove(self.logo)
            self.logo = None
