# Where does a screen update spend its time? Copy this over code.py on the box; it prints a table and stops.
# Each test changes something, then calls refresh() by hand (auto_refresh is off), and times both steps.
# Run at two bus speeds: the part that gets 4x slower at 100 kHz is wire time, the rest is CPU.
#   wire = (t100 - t400) / 3        cpu = t400 - wire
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


def us():
    return time.monotonic_ns() // 1000


def build():
    pal = displayio.Palette(2)
    pal[0], pal[1] = 0x000000, 0xFFFFFF
    border = displayio.Bitmap(W, H, 2)
    for x in range(W):
        border[x, 0] = border[x, H - 1] = 1
    for y in range(H):
        border[0, y] = border[W - 1, y] = 1
    aligned = displayio.Bitmap(8, 8, 2)        # inside one 8-row page
    straddle = displayio.Bitmap(8, 8, 2)       # crosses two pages
    strip = displayio.Bitmap(W, 8, 2)          # one full page
    g = displayio.Group()
    g.append(displayio.TileGrid(border, pixel_shader=pal))
    g.append(displayio.TileGrid(aligned, pixel_shader=pal, x=60, y=8))
    g.append(displayio.TileGrid(straddle, pixel_shader=pal, x=80, y=12))
    g.append(displayio.TileGrid(strip, pixel_shader=pal, x=0, y=24))
    text = label.Label(terminalio.FONT, text="loops/s 00000", color=0xFFFFFF, x=6, y=52)
    g.append(text)
    return g, border, aligned, straddle, strip, text


def run(hz, parts):
    g, border, aligned, straddle, strip, text = parts
    displayio.release_displays()
    i2c = busio.I2C(board.GP3, board.GP2, frequency=hz)
    bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=0x3C)
    screen = SH1106(bus, width=W, height=H, colstart=2, auto_refresh=False)
    screen.root_group = g
    screen.refresh(target_frames_per_second=None)

    def flip_pixel(bmp):
        def change(i):
            bmp[1, 1] = i % 2
        return change

    def flip_corners(i):
        border[1, 1] = border[W - 2, H - 2] = i % 2

    def flip_strip(i):
        strip[2, 2] = strip[W - 3, 5] = i % 2

    def set_text(i):
        text.text = "loops/s %05d" % (10000 + i)

    def nothing(i):
        pass

    tests = [
        ("nothing changed", nothing),
        ("8x8 in one page", flip_pixel(aligned)),
        ("8x8 across 2 pages", flip_pixel(straddle)),
        ("128x8 one page", flip_strip),
        ("Label text", set_text),
        ("whole screen", flip_corners),
    ]
    results = {}
    for name, change in tests:
        change_total = refresh_total = refresh_max = 0
        for i in range(REPEATS):
            t0 = us()
            change(i)
            t1 = us()
            screen.refresh(target_frames_per_second=None)
            t2 = us()
            change_total += t1 - t0
            refresh_total += t2 - t1
            refresh_max = max(refresh_max, t2 - t1)
        results[name] = (change_total // REPEATS, refresh_total // REPEATS, refresh_max)
    i2c.deinit()
    return tests, results


parts = build()
_, fast = run(400000, parts)
tests, slow = run(100000, parts)

print()
print("all times in microseconds, average of", REPEATS)
print("%-20s %8s %9s %9s %8s %8s" % ("test", "change", "refr@400", "refr@100", "wire", "cpu"))
for name, _ in tests:
    c, r400, m400 = fast[name]
    _, r100, _ = slow[name]
    wire = (r100 - r400) // 3
    print("%-20s %8d %9d %9d %8d %8d" % (name, c, r400, r100, wire, r400 - wire))
print()
print("change = the Python line that edits the picture. refr = screen.refresh() after it.")
while True:
    pass
