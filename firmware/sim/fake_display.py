# Stands in for lib/box/display.py Display. It keeps what the engine asked the OLED to show, so tests can read it,
# and counts refresh() calls so tests can check when the engine sends the screen.
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CIRCUITPY", "lib"))

from box import bootanim  # noqa: E402

W, H = 128, 64


class FakeDisplay:
    def __init__(self):
        self.ok = True
        self.dirty = True
        self.refreshes = []                     # the engine time of every refresh() that sent something
        self.forced = 0                         # how many times the engine forced an unbudgeted send
        self.clock = None                       # set by tests that want refresh times
        self._view = None                       # the last View (view.py) the engine asked for
        self._splash = None                     # the boot frame on screen, or None
        self.splash_frames = []                 # every frame shown, so tests can check the boot
        self.stages = []                        # every boot stage shown (bootanim.stage tuples)
        self.card = None                        # the team card the engine asked for
        self.step_ms = 125                      # the engine keeps this set, like on the real screen
        self.send_cost = 8                      # ms the next send would take; tests set it to play a big change

    def show(self, view):
        """The View to draw. Only a changed View needs a send."""
        if view != self._view:
            self._view = view
            self.dirty = True

    def hit(self, pads):
        """The real screen restarts a fade here. The pretend box draws no fades, so there is nothing to do."""

    def send_ms(self):
        """Like the real screen: what the next refresh() would cost in ms, or 0 if nothing waits."""
        return self.send_cost if self.dirty else 0

    def refresh(self, now=None):
        if self.dirty:
            self.dirty = False
            self.refreshes.append(self.clock() if self.clock else None)

    def force(self):
        """Send everything now, ignoring the budget (the mic recording is about to stop the loop)."""
        self.forced += 1
        self.dirty = True
        self.refresh()

    def splash_begin(self, path):
        """Like the real screen: (frame_count, ms_per_frame) for a good splash.bin, None for a missing or bad one."""
        try:
            with open(path, "rb") as f:
                info = bootanim.parse_header(f.read(bootanim.HEADER_BYTES))
        except OSError:
            return None
        if info is not None:
            self._splash = -1
        return info

    def splash_frame(self, index):
        if self._splash is not None:
            self._splash = index
            self.splash_frames.append(index)
            self.dirty = True

    def boot_card(self, text, logo_rows):
        self.card = (text, logo_rows)

    def boot_stage(self, st):
        """Like the real screen: remember the stage so tests can check the hand-off."""
        if self._splash is not None:
            self.stages.append(st)
            self.dirty = True

    def splash_end(self):
        if self._splash is not None:
            self._splash = None
            self.dirty = True

    def snapshot(self):
        """Everything on the screen, as plain data for tests: the View, plus three short keys for quick checks:
        top (the label), big (the takeover's value, else the note line) and steps (the step row's lit cells)."""
        v = self._view
        if v is None:
            return {"view": None, "top": "", "big": "", "steps": [False] * 16, "splash": self._splash}
        take = v["take"]
        big = take["value"] if take else v["note"]
        return {"view": v, "top": v["label"][0], "big": big, "steps": [bool(f & 1 or f & 4) for f in v["row"]],
                "splash": self._splash}
