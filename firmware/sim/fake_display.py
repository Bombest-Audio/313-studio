# Stands in for lib/box/display.py Display. It keeps what the engine asked the OLED to show, so the app can draw it.
W, H = 128, 64


class FakeDisplay:
    def __init__(self):
        self.ok = True
        self._top = ""
        self._big = ""
        self._steps = [False] * 16
        self._logo = None

    def show(self, top, big, steps_on, playhead):
        self._top = top[:21]                    # the real screen fits 21 small or 10 big characters
        self._big = big[:10]
        self._steps = [bool(steps_on[s] or s == playhead) for s in range(16)]

    def show_logo(self, rows):
        self._logo = list(rows)

    def hide_logo(self):
        self._logo = None

    def snapshot(self):
        """Everything on the screen, as plain data for the live link."""
        return {"top": self._top, "big": self._big, "steps": list(self._steps), "logo": self._logo}
