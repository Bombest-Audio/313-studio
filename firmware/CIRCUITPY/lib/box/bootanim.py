# The boot's timeline. Pure Python, so CPython tests can reach it.
#
# The animation frames are drawn ahead of time by firmware/tools/make_splash.py and stored in splash.bin, one every
# MS_PER_FRAME. This module says which frame belongs to a moment, and what else is on screen after it (docs/box-ux.md B9).
# The engine asks it from the main loop, so the boot never blocks the loop and a late frame is skipped, not shown late.
#
#   0 - 800 ms     16 steps light up at 50 ms each over fading static
#   800 ms         one white frame, then "313" slams in with its rows glitching into line
#   800 - 1020 ms  the step row squashes up into a single rule
#   1200 - 1450 ms the tagline dithers in
#   1450 - 2000 ms hold
#   With a team card:   2000-2200 "313" dithers out, 2200-2400 card dithers in, hold to 3600,
#                       3600-3800 card and tagline dither out, 3800-3990 the rule drops from y51 and splits into the
#                       step row at y58, 3990 the play screen, and the pad grid dithers in over 4 frames (ready at ~4.2 s).
#   Without a card:     2000-2200 "313" and the tagline dither out, 2200-2390 the rule drops, then the play screen.

MAGIC = b"313S"
HEADER_BYTES = 8
FRAME_BYTES = 1024            # 128 x 64 pixels, 1 bit each
MS_PER_FRAME = 50
ANIMATION_MS = 1500           # the last frame is reached here and then held
HOLD_MS = 500
TOTAL_MS = ANIMATION_MS + HOLD_MS     # the animation alone (no card, no hand-off), as the first version played it
DITHER_MS = 200               # a dither in or out takes this long, in 4 steps of 50 ms (5 levels, 0 = nothing hidden)
DROP_MS = 190                 # the rule drops and splits into the strip
CARD_IN, CARD_HOLD_END, CARD_OUT_END, CARD_DROP_END = 2200, 3600, 3800, 3990
NO_CARD_DROP, NO_CARD_DROP_END = 2200, 2390
GRID_IN_MS = 200              # the pad grid dithers in above the step row: levels 3, 2, 1, 0, 50 ms each
DEFAULT_TEXT = "313 READY"


def parse_header(head):
    """(frame_count, ms_per_frame) from the first 8 bytes of splash.bin, or None if it is not a splash file."""
    if len(head) < HEADER_BYTES or bytes(head[:4]) != MAGIC:
        return None
    count = head[4] | (head[5] << 8)
    ms = head[6] | (head[7] << 8)
    if count < 1 or ms < 1:
        return None
    return count, ms


def frame_at(ms, count=30, ms_per_frame=MS_PER_FRAME):
    """The frame to show ms after the boot started. Past the last frame it keeps showing the last one."""
    if ms <= 0:
        return 0
    return min(count - 1, ms // ms_per_frame)


def frame_offset(index):
    """Where frame `index` starts in splash.bin."""
    return HEADER_BYTES + index * FRAME_BYTES


def done(ms):
    return ms >= TOTAL_MS


def has_card(boot_text, logo):
    """Is there a team card to show? Only when the team set a boot text of their own, or a logo."""
    return bool(logo) or boot_text not in ("", DEFAULT_TEXT)


def _level(n, d):
    """n of d done -> a dither level 0..4."""
    return max(0, min(4, (n * 4 + d // 2) // d))


def stage(ms, card, count=30, ms_per_frame=MS_PER_FRAME):
    """What the screen shows ms after the boot started, as a tuple:
       (frame, top, tag, card_shown, drop, glitch, ready)
    frame: the animation frame under everything. top: dither level (0..4) over the area where "313" or the card is.
    tag: the same over the tagline. card_shown: the card layer is up. drop: None, or 0..4 steps of the rule's drop.
    grid: the dither level (3 to 0) still hiding the pad grid as it comes in. ready: the play screen is up."""
    frame = frame_at(ms, count, ms_per_frame)
    if card:
        if ms < 2000:
            return frame, 0, 0, False, None, 0, False
        if ms < CARD_IN:
            return frame, _level(ms - 2000, DITHER_MS), 0, False, None, 0, False
        if ms < 2400:
            return frame, 4 - _level(ms - CARD_IN, DITHER_MS), 0, True, None, 0, False
        if ms < CARD_HOLD_END:
            return frame, 0, 0, True, None, 0, False
        if ms < CARD_OUT_END:
            lv = _level(ms - CARD_HOLD_END, DITHER_MS)
            return frame, lv, lv, True, None, 0, False
        if ms < CARD_DROP_END:
            return frame, 4, 4, False, _level(ms - CARD_OUT_END, DROP_MS), 0, False
        start = CARD_DROP_END
    else:
        if ms < 2000:
            return frame, 0, 0, False, None, 0, False
        if ms < NO_CARD_DROP:
            lv = _level(ms - 2000, DITHER_MS)
            return frame, lv, lv, False, None, 0, False
        if ms < NO_CARD_DROP_END:
            return frame, 4, 4, False, _level(ms - NO_CARD_DROP, DROP_MS), 0, False
        start = NO_CARD_DROP_END
    dt = ms - start
    return frame, 0, 0, False, None, max(0, 3 - dt // 50), True


def finished(ms, card):
    """Has the boot, the grid dithering in included, run its course?"""
    return ms >= (CARD_DROP_END if card else NO_CARD_DROP_END) + GRID_IN_MS


def card_layout(text, has_logo):
    """Where the team card's text goes: (scale, x, y, text). With a logo (32 x 32 at x48, y0) the text sits under it
    at scale 2. Without, up to 7 characters fill the card at scale 3, and anything longer drops to scale 2."""
    text = text[:10]
    if has_logo:
        scale, y = 2, 34
    elif len(text) <= 7:
        scale, y = 3, 15
    else:
        scale, y = 2, 18
    return scale, (128 - len(text) * 6 * scale) // 2, y, text


class Player:
    """Plays the boot on a screen (display.py, or the simulator's stand-in), one stage per call. The engine decides
    when to call; this decides what goes up. It never waits: a late frame is skipped, not shown late."""

    def __init__(self, display):
        self._display = display
        self._run = None               # (started at ms, frame count, ms per frame, has a team card) while it plays
        self._last = None              # the last stage shown
        self._ready = False            # has the play screen gone up under the grid's dither?

    @property
    def playing(self):
        return self._run is not None

    def begin(self, path, boot_text, logo, now):
        """Start the animation in the splash file at `path`. Returns False if there is no screen or no usable file."""
        info = self._display.splash_begin(path) if self._display else None
        if info is None:
            return False
        card = has_card(boot_text, logo)
        if card:
            self._display.boot_card(boot_text, logo)
        self._run = (now, info[0], info[1], card)
        self._last = None
        self._ready = False
        return True

    def step(self, now, draw):
        """Show what belongs to this moment. draw(now) puts the play screen up, for the hand-off.
        Returns True once the boot has run its course; the caller then calls end()."""
        started, count, ms, card = self._run
        t = now - started
        if finished(t, card):
            return True
        st = stage(t, card, count, ms)
        last = self._last
        if st == last:
            return False
        self._last = st
        display = self._display
        if last is None or st[0] != last[0]:
            display.splash_frame(st[0])
        if st[6] and not self._ready:
            self._ready = True         # the play screen goes up under the dither: draw all of it now
            draw(now)
            display.boot_stage(st)
            display.force()
            return False
        display.boot_stage(st)
        display.refresh()
        return False

    def end(self):
        """The boot is over, or a press skipped it: take the boot layers off."""
        self._run = None
        self._display.splash_end()
