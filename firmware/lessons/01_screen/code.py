# Lesson 01: words on the screen.
# Still no buttons. Just the I2C bus, the OLED and the same main loop as lesson 00.
#
# What to notice:
#   1. The screen is a separate chip. The Pico talks to it over two wires (I2C) and finds it by its address, 0x3C.
#   2. Two driver chips are sold on these 1.3 in screens: SH1106 and SSD1306. They need different code.
#      The border test below tells you which one yours has. Write the answer in pins.py (OLED_DRIVER).
#   3. You never "draw a frame". You build a group of things to show, and displayio sends changes to the screen
#      by itself. Change a label's text and it appears a moment later.
#   4. Sending pixels costs time. Watch the loop count drop compared with the count lesson 00 printed.
#   5. Press Ctrl-C. The screen keeps working and now shows the serial console text instead.
import board
import busio
import displayio
import i2cdisplaybus
import supervisor
import terminalio
from adafruit_display_text import label

# ---- Things to change and save. Each one is a small experiment. ----
DRIVER = "SH1106"          # try "SSD1306" to see what the wrong driver looks like
COLSTART = 2               # SH1106 only: which of its 132 columns is the left edge. Try 0 or 4.
I2C_HZ = 400000            # bus speed. Try 100000: on the first box the first draw went from 50 ms to 127 ms.
UPDATE_MS = 1000           # how often the bottom line changes. Try 50: on the first box each change stopped
                           # the loop for 13 to 17 ms, and the loop count fell by about a third.

W, H = 128, 64             # the screen in pixels. (0, 0) is the top left. x goes right, y goes down.
SCREEN_ADDRESS = 0x3C


# The clock from lesson 00: whole ms from supervisor.ticks_ms(), counted up past its restart every 2**29 ms.
PERIOD = 2 ** 29
last_ticks = supervisor.ticks_ms()
base = -last_ticks


def now_ms():
    global last_ticks, base
    t = supervisor.ticks_ms()
    if t < last_ticks:
        base += PERIOD
    last_ticks = t
    return base + t


# ---- Part 1: open the I2C bus and see who answers. ----
# I2C is two wires shared by many chips: SDA carries the data, SCL is the clock that paces it.
# Every chip on the bus has a 7-bit address. The Pico calls an address and waits for a chip to answer.
displayio.release_displays()                   # let go of the screen if the last program left it set up
i2c = busio.I2C(board.GP3, board.GP2, frequency=I2C_HZ)    # SCL is GP3, SDA is GP2

while not i2c.try_lock():                      # only one piece of code may use the bus at a time
    pass
found = i2c.scan()
i2c.unlock()
print()
print("I2C answers from:", [hex(a) for a in found])
if SCREEN_ADDRESS not in found:
    raise RuntimeError("No screen at 0x3C. Check the screen's 4 wires: power, ground, SDA, SCL.")

# ---- Part 2: start the screen driver. ----
# The "bus" knows how to send bytes to address 0x3C. The driver knows what those bytes mean for this chip.
bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=SCREEN_ADDRESS)
if DRIVER == "SSD1306":
    from adafruit_displayio_ssd1306 import SSD1306
    screen = SSD1306(bus, width=W, height=H)
else:
    from adafruit_displayio_sh1106 import SH1106
    screen = SH1106(bus, width=W, height=H, colstart=COLSTART)   # SH1106 has 132 columns, the glass shows 128

# ---- Part 3: build what to show. ----
# A Bitmap is a grid of numbers, one per pixel. A Palette turns each number into a colour (0 = off, 1 = on).
# A TileGrid puts a bitmap on the screen. A Group holds everything the screen shows.
border = displayio.Bitmap(W, H, 2)
for x in range(W):
    border[x, 0] = 1                # top edge
    border[x, H - 1] = 1            # bottom edge
for y in range(H):
    border[0, y] = 1                # left edge
    border[W - 1, y] = 1            # right edge

palette = displayio.Palette(2)
palette[0] = 0x000000
palette[1] = 0xFFFFFF

# terminalio.FONT is built in: 6 pixels wide, 12 tall. scale=2 doubles it. x, y is the left middle of the text.
title = label.Label(terminalio.FONT, text="313 BOX", color=0xFFFFFF, scale=2, x=22, y=18)   # 7 letters x 12 px = 84 wide, (128 - 84) / 2 = 22
driver_line = label.Label(terminalio.FONT, text=DRIVER + " driver", color=0xFFFFFF, x=6, y=38)
bottom_line = label.Label(terminalio.FONT, text="starting", color=0xFFFFFF, x=6, y=52)

group = displayio.Group()
group.append(displayio.TileGrid(border, pixel_shader=palette))
group.append(title)
group.append(driver_line)
group.append(bottom_line)

# The first draw sends every pixel. Time it once, by hand, so you can see what a full screen costs.
screen.auto_refresh = False
screen.root_group = group
started = now_ms()
screen.refresh(target_frames_per_second=None)
print("first full draw took", now_ms() - started, "ms at", I2C_HZ // 1000, "kHz")
screen.auto_refresh = True                     # from now on displayio sends changes by itself

# The border test. Look at the screen:
#   Clean box, all 4 edges touch the glass  ->  DRIVER is right. Put it in pins.py as OLED_DRIVER.
#   Picture shifted, an edge missing, or a strip of random dots on one side  ->  try the other COLSTART.
#   Scrambled stripes or nothing at all  ->  wrong chip. Switch DRIVER and save again.
print("look at the screen: is the border a clean box on all 4 sides?")
print()

# ---- Part 4: the main loop from lesson 00, now with a screen. ----
# The screen is sent its changes in the background, between lines of your code. While that happens, the loop
# is stopped. The longest gap between two passes shows how long one stop lasts: that is how late a beat or a
# button press could be.
next_update = now_ms() + UPDATE_MS
loops = 0
updates = 0
previous = now_ms()
longest = 0

while True:
    loops += 1
    now = now_ms()
    gap = now - previous
    previous = now
    if gap > longest:
        longest = gap
    if now < next_update:
        continue

    updates += 1
    per_second = loops * 1000 // UPDATE_MS
    text = "loops/s " + str(per_second)
    if bottom_line.text != text:              # only touch the label when the words change: each change costs a send
        bottom_line.text = text
    if updates % max(1, 1000 // UPDATE_MS) == 0:
        print("loop ran about", per_second, "times a second   longest pass", longest, "ms")
        longest = 0
    next_update += UPDATE_MS
    loops = 0
