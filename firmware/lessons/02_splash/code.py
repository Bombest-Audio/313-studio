# Lesson 02: the splash screen.
# The box plays a short animation when it starts. This lesson shows how. Still no buttons.
#
# What to notice:
#   1. The box does not draw the animation live. Noise, glitches and dithering are too slow for it.
#      A program on a computer (tools/make_splash.py) draws every frame ahead of time and saves them in splash.bin.
#   2. The box only plays the frames back. One frame is 128 x 64 pixels at 1 bit each, so 1024 bytes.
#   3. The loop picks the frame by the clock, not by counting. If one screen update runs late, the loop skips
#      ahead. The animation stays in time and the beat is never held up.
#   4. A full screen update costs about 50 ms, so the animation can run at about 20 frames a second.
#   5. Dithering fakes grey on a screen with only black and white. Part 4 shows how.
#
# This lesson needs splash.bin on the CIRCUITPY drive. The full box already has it.
import board
import busio
import displayio
import i2cdisplaybus
import bitmaptools
import io
import supervisor
from adafruit_displayio_sh1106 import SH1106
from box import pixfont                         # the small pixel font the splash uses (lib/box/pixfont.py)

# ---- Things to change and save. Each one is a small experiment. ----
SPEED = 1.0                # 1.0 is normal. Try 0.25 to watch the glitch frames one by one.
WORD = "MAKE A BEAT"       # the words that dither in at the end. Letters, numbers and a few signs only.
HOLD_MS = 1500             # how long the last picture stays before the animation starts over
SPLASH_FILE = "/splash.bin"

W, H = 128, 64
FRAME_BYTES = W // 8 * H   # 16 bytes a row, 64 rows
HEADER_BYTES = 8


# The clock from lesson 00.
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


# ---- Part 1: the screen, as in lesson 01. ----
displayio.release_displays()
i2c = busio.I2C(board.GP3, board.GP2, frequency=400000)
bus = i2cdisplaybus.I2CDisplayBus(i2c, device_address=0x3C)
screen = SH1106(bus, width=W, height=H, colstart=2, auto_refresh=False)

picture = displayio.Bitmap(W, H, 2)             # one frame. 2 colours, so 1 bit a pixel.
palette = displayio.Palette(2)
palette[0] = 0x000000
palette[1] = 0xFFFFFF
group = displayio.Group()
group.append(displayio.TileGrid(picture, pixel_shader=palette))
screen.root_group = group

# ---- Part 2: read one frame from the file into the bitmap. ----
# splash.bin starts with 8 bytes: the letters 313S, how many frames there are, and how many ms each one shows.
# Then come the frames. In every byte the leftmost pixel is the top bit.
# bitmaptools.readinto copies bytes from a file straight into a bitmap, much faster than a Python loop.
# It can read a byte's bits in either order. The check below asks it with one byte, so we do not have to guess.
probe = displayio.Bitmap(8, 1, 2)
bitmaptools.readinto(probe, io.BytesIO(b"\x80"), bits_per_pixel=1, reverse_pixels_in_element=True)
LEFT_BIT_FIRST = probe[0, 0] == 1
print("reverse_pixels_in_element =", LEFT_BIT_FIRST, "(True means the top bit is the left pixel)")

splash = open(SPLASH_FILE, "rb")
head = splash.read(HEADER_BYTES)
if head[:4] != b"313S":
    raise RuntimeError("splash.bin is not a splash file. Run python3 firmware/tools/make_splash.py on your computer.")
FRAMES = head[4] | (head[5] << 8)
MS_PER_FRAME = int((head[6] | (head[7] << 8)) / SPEED)
print(FRAMES, "frames,", MS_PER_FRAME, "ms each")


def show_frame(index):
    splash.seek(HEADER_BYTES + index * FRAME_BYTES)
    bitmaptools.readinto(picture, splash, bits_per_pixel=1, reverse_pixels_in_element=LEFT_BIT_FIRST)
    screen.refresh(target_frames_per_second=None)


# ---- Part 3: play the frames by the clock. ----
# Which frame belongs to now? Divide the time since the start by the time one frame shows.
# If the last frame took too long, this jumps over the ones we missed instead of showing them late.
# Two things can go wrong: the number can run past the last frame, so we cap it, and the same frame can
# come up twice in a row, so we only send a frame when it has changed.
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))   # a 4 x 4 pattern of the numbers 0 to 15


def draw_word_dithered(level):
    """Show the word with only the pixels whose Bayer number is below `level`. Level 0 shows nothing, 16 shows all."""
    x0 = (W - pixfont.text35_width(WORD)) // 2
    pixfont.draw35(WORD, x0, 30, lambda x, y: picture.__setitem__((x, y), 1),
                   lambda x, y: BAYER[y & 3][x & 3] < level)


started = now_ms()
shown = -1
skipped = 0
longest = 0
phase = "play"

while True:
    now = now_ms()
    if phase == "play":
        frame = min(FRAMES - 1, (now - started) // MS_PER_FRAME)
        if frame != shown:
            if frame > shown + 1 and shown >= 0:
                skipped += frame - shown - 1
            began = now_ms()
            show_frame(frame)
            took = now_ms() - began
            if took > longest:
                longest = took
            shown = frame
        if frame == FRAMES - 1:
            phase = "hold"
            print("played. skipped", skipped, "frames. slowest frame", longest, "ms")
            hold_until = now + HOLD_MS
    elif phase == "hold":
        if now >= hold_until:
            # ---- Part 4: dither a word in. ----
            # A pixel shows when its Bayer number is below the level. As the level rises from 0 to 16, more
            # pixels switch on, in a fixed scattered order. From far away the word looks like it fades in.
            picture.fill(0)
            for level in range(0, 17):
                draw_word_dithered(level)
                screen.refresh(target_frames_per_second=None)
            phase = "end"
            hold_until = now_ms() + HOLD_MS
    elif now >= hold_until:                       # start over
        started = now_ms()
        shown = -1
        skipped = 0
        longest = 0
        phase = "play"
