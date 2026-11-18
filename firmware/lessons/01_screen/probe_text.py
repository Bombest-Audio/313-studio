# Fixed-width text grid vs Label. Copy this over code.py on the box; it prints a table and stops.
#
# A Label rebuilds its whole line every time .text changes, and the whole line is redrawn.
# TextGrid is one TileGrid cut from the font's bitmap: one tile per character. Changing a character changes
# one tile number, so only that character's 6 x 12 pixels are redrawn.
import time

import board
import busio
import displayio
import i2cdisplaybus
import terminalio
from adafruit_display_text import label
from adafruit_displayio_sh1106 import SH1106

W, H = 128, 64
REPEATS = 20


class TextGrid:
    """Fixed-width text. x, y is the top left corner (a Label's y is the middle of the text)."""

    def __init__(self, font, cols, palette, x=0, y=0, scale=1):
        self.font = font
        self.cols = cols
        w, h = font.get_bounding_box()[:2]
        self.grid = displayio.TileGrid(font.bitmap, pixel_shader=palette, width=cols, height=1,
                                       tile_width=w, tile_height=h)
        self.group = displayio.Group(x=x, y=y, scale=scale)
        self.group.append(self.grid)
        self._tiles = {}                  # character -> tile number, so the font is only searched once per letter
        self._text = ""
        self.text = " " * cols

    def _tile(self, ch):
        t = self._tiles.get(ch)
        if t is None:
            glyph = self.font.get_glyph(ord(ch))
            t = glyph.tile_index if glyph else self._tile("?")
            self._tiles[ch] = t
        return t

    @property
    def text(self):
        return self._text

    @text.setter
    def text(self, value):
        value = value[:self.cols]
        value = value + " " * (self.cols - len(value))
        old = self._text
        for i in range(self.cols):
            ch = value[i]
            if not old or old[i] != ch:   # only touch the tiles that change
                self.grid[i] = self._tile(ch)
        self._text = value


def us():
    return time.monotonic_ns() // 1000


def palette():
    pal = displayio.Palette(2)
    pal[0], pal[1] = 0x000000, 0xFFFFFF
    return pal


def last_digit(i):
    return "loops/s %05d" % (10000 + i)          # usually only the last digit changes


def big_digit(i):
    return "%05d" % (10000 + i)                  # 5 characters: fits the screen at scale 2 (5 x 12 = 60 px)


def all_digits(i):
    return "loops/s %05d" % (11111 * (i % 9 + 1))  # all 5 digits change every time


def label_test(y, scale, make_text):
    def build():
        t = label.Label(terminalio.FONT, text=make_text(99), color=0xFFFFFF, x=4, y=y, scale=scale)

        def change(i):
            t.text = make_text(i)
        return t, change
    return build


def grid_test(y, scale, make_text):
    def build():
        t = TextGrid(terminalio.FONT, 13 if scale == 1 else 5, palette(), x=4, y=y, scale=scale)
        t.text = make_text(99)

        def change(i):
            t.text = make_text(i)
        return t.group, change
    return build


# TileGrid y is the top row. Pages are 8 rows: a 12-row line starting on row 48 fills pages 6 and 7 only;
# starting on row 46 it spills into page 5 as well. The Label's y=52 is its middle, so its top is about row 46.
TESTS = [
    ("Label, last digit", label_test(52, 1, last_digit)),
    ("Label, all digits", label_test(52, 1, all_digits)),
    ("Grid, last digit", grid_test(48, 1, last_digit)),
    ("Grid, all digits", grid_test(48, 1, all_digits)),
    ("Grid, last, row 46", grid_test(46, 1, last_digit)),
    ("Label x2, last digit", label_test(44, 2, big_digit)),    # middle 44: rows 32-55
    ("Grid x2, last digit", grid_test(32, 2, big_digit)),      # top 32: rows 32-55, 3 pages
]


def run(hz):
    displayio.release_displays()
    i2c = busio.I2C(board.GP3, board.GP2, frequency=hz)
    bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=0x3C)
    screen = SH1106(bus, width=W, height=H, colstart=2, auto_refresh=False)
    results = {}
    for name, build in TESTS:
        thing, change = build()
        root = displayio.Group()
        root.append(thing)
        screen.root_group = root
        screen.refresh(target_frames_per_second=None)        # full draw, not timed
        change_total = refresh_total = 0
        for i in range(REPEATS):
            t0 = us()
            change(i)
            t1 = us()
            screen.refresh(target_frames_per_second=None)
            t2 = us()
            change_total += t1 - t0
            refresh_total += t2 - t1
        results[name] = (change_total // REPEATS, refresh_total // REPEATS)
    i2c.deinit()
    return results


fast = run(400000)
slow = run(100000)

print()
print("all times in microseconds, average of", REPEATS)
print("%-22s %7s %9s %9s %7s %7s %8s" % ("test", "change", "refr@400", "refr@100", "wire", "cpu", "stall"))
for name, _ in TESTS:
    c, r400 = fast[name]
    r100 = slow[name][1]
    wire = (r100 - r400) // 3
    print("%-22s %7d %9d %9d %7d %7d %8d" % (name, c, r400, r100, wire, r400 - wire, c + r400))
print()
print("stall = change + refresh at 400 kHz: how long the main loop would stop.")
while True:
    pass
