# Stands in for lib/box/display.py Display. It keeps what the engine asked the OLED to show, so the app can draw it,
# and counts refresh() calls so tests can check when the engine sends the screen.
W, H = 128, 64


class FakeDisplay:
    def __init__(self):
        self.ok = True
        self.dirty = True
        self.refreshes = []                     # the engine time of every refresh() that sent something
        self.clock = None                       # set by tests that want refresh times
        self._top = ""
        self._big = ""
        self._steps = [False] * 16
        self._logo = None

    def show(self, top, big, steps_on, playhead):
        new = (top[:21], big[:10], [bool(steps_on[s] or s == playhead) for s in range(16)])
        if new != (self._top, self._big, self._steps):   # the real screen fits 21 small or 10 big characters
            self._top, self._big, self._steps = new
            self.dirty = True

    def refresh(self):
        if self.dirty:
            self.dirty = False
            self.refreshes.append(self.clock() if self.clock else None)

    def show_logo(self, rows):
        self._logo = list(rows)
        self.dirty = True

    def hide_logo(self):
        if self._logo is not None:
            self._logo = None
            self.dirty = True

    def snapshot(self):
        """Everything on the screen, as plain data for the live link."""
        return {"top": self._top, "big": self._big, "steps": list(self._steps), "logo": self._logo}
