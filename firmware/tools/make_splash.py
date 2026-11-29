#!/usr/bin/env python3
"""Make firmware/CIRCUITPY/splash.bin: the boot animation, drawn ahead of time.

The boot screen (Claude Design: "Boot Screen v2") uses per-pixel noise, glitch shifts and dithering. That is far too
slow to draw live in CircuitPython, so this script draws every frame once on the computer and the box only plays
them back. The drawing code is a straight port of the design's animD(), so the frames match it pixel for pixel.

Run it from the repo root after changing the animation, and commit the new splash.bin:
    python3 firmware/tools/make_splash.py

splash.bin layout:
    bytes 0-3   b"313S"
    bytes 4-5   frame count, 16-bit little endian
    bytes 6-7   milliseconds each frame stays on screen, 16-bit little endian
    then        one 1024-byte frame per step: 64 rows of 16 bytes, the leftmost pixel in the top bit of a byte.
                Frame i is the picture at i * MS_PER_FRAME ms. The last frame is the hold picture.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "CIRCUITPY", "lib"))

from box import pixfont  # noqa: E402

W, H = 128, 64
MS_PER_FRAME = 50
LAST_MS = 1450            # the tagline is fully in by 1450 ms; the design holds that picture after
TAGLINE = "MAKE A BEAT"
BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
MAGIC = b"313S"
OUT = os.path.join(ROOT, "CIRCUITPY", "splash.bin")


def js_round(x):
    """JavaScript's Math.round: halves round up, which Python's round() does not do."""
    return math.floor(x + 0.5)


def rng(seed):
    """The design's xorshift32 random numbers in [0, 1). Same sequence as the JavaScript."""
    s = (seed & 0xFFFFFFFF) or 1

    def next_value():
        nonlocal s
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        return s / 4294967296

    return next_value


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


class Frame:
    def __init__(self):
        self.px = bytearray(W * H)

    def set(self, x, y, v=1):
        if 0 <= x < W and 0 <= y < H:
            self.px[y * W + x] = v

    def xor(self, x, y):
        if 0 <= x < W and 0 <= y < H:
            self.px[y * W + x] ^= 1

    def rect(self, x, y, w, h, v):
        for j in range(h):
            for i in range(w):
                self.set(x + i, y + j, v)

    def rect_outline(self, x, y, w, h):
        for i in range(w):
            self.set(x + i, y)
            self.set(x + i, y + h - 1)
        for j in range(h):
            self.set(x, y + j)
            self.set(x + w - 1, y + j)

    def mark_box(self, value):
        """The 2 px case mark box, cut 1 px short of each 30 px digit."""
        self.rect(4, 12, 2, 27, value)
        self.rect(122, 12, 2, 27, value)
        for y in (12, 37):
            for x, width in ((4, 8), (44, 4), (80, 4), (116, 8)):
                self.rect(x, y, width, 2, value)

    def logo(self, x0, y0, scale, shift=None, value=1):
        self.mark_box(value)
        for g in range(3):
            gx = x0 + g * 6 * scale
            glyph = pixfont.LOGO_313[g]
            for r in range(7):
                for c in range(5):
                    if glyph[r][c] != "#":
                        continue
                    for yy in range(scale):
                        y = y0 + r * scale + yy
                        dx = shift(y) if shift else 0
                        for xx in range(scale):
                            self.set(gx + c * scale + xx + dx, y, value)

    def to_bytes(self):
        out = bytearray()
        for y in range(H):
            row = self.px[y * W:(y + 1) * W]
            for bx in range(W // 8):
                b = 0
                for k in range(8):
                    b = (b << 1) | row[bx * 8 + k]
                out.append(b)
        return bytes(out)


def draw_frame(t):
    """The picture t milliseconds into the boot. A port of animD() in Boot Screen v2.dc.html."""
    fb = Frame()
    f = t // 40
    if t < 800:
        # 0-800 ms: 16 steps light at 50 ms each over fading static; every fourth step flashes the frame.
        r = rng(f * 7919 + 1)
        density = 0.14 * (1 - t / 800)
        for i in range(W * 50):
            if r() < density:
                fb.px[i] = 1
        idx = t // 50
        for i in range(16):
            x = 1 + i * 8
            if i < idx:
                fb.rect_outline(x, 56, 6, 6)
            elif i == idx:
                fb.rect(x, 56, 6, 6, 1)
            else:
                fb.rect(x, 61, 6, 1, 1)
        if idx % 4 == 0 and t % 50 < 25:
            fb.rect_outline(0, 0, W, 54)
            fb.rect_outline(1, 1, W - 2, 52)
        return fb
    u = t - 800
    if u < 30:
        # one frame of full white with 313 cut out of it
        fb.rect(0, 0, W, H, 1)
        fb.logo(13, 5, 6, value=0)
        return fb
    k = max(0.0, 1 - (u - 30) / 350)
    tear = 440 < u < 500

    def shift(y):
        if tear and 20 <= y < 28:
            return 4
        v = rng((y >> 2) * 977 + f * 13 + 3)()
        return js_round((v * 2 - 1) * 22 * k)

    fb.logo(13, 5, 6, shift=shift)
    if u < 300:
        y = 5 + int(u * 0.16) % 46
        for x in range(W):
            fb.xor(x, y)
    if u < 220:
        # the 16 steps squash up into the rule
        p = ease(u / 220)
        h = max(1, js_round(6 - 5 * p))
        y = js_round(56 - 5 * p)
        w = 6 + js_round(2 * p)
        for i in range(16):
            fb.rect(1 + i * 8, y, w, h, 1)
    else:
        fb.rect(1, 51, 126, 1, 1)
    if u > 400:
        level = min(16, int((u - 400) / 250 * 17))
        pixfont.draw35(TAGLINE, 42, 56, fb.set, lambda x, y: BAYER[y & 3][x & 3] < level)
    return fb


def build():
    times = list(range(0, LAST_MS + 1, MS_PER_FRAME))
    header = MAGIC + struct.pack("<HH", len(times), MS_PER_FRAME)
    return header + b"".join(draw_frame(t).to_bytes() for t in times)


def main():
    data = build()
    with open(OUT, "wb") as f:
        f.write(data)
    print("wrote %s: %d frames, %d bytes" % (os.path.relpath(OUT, os.path.dirname(ROOT)), (len(data) - 8) // 1024, len(data)))


if __name__ == "__main__":
    main()
