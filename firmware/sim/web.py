# The pretend box inside a web page: app/src/sim/boxWorker.ts runs this in Pyodide, in a Web Worker. It is the same
# SimBox and SimSerial the tests and serve.py use, plus three things a page needs: its own clock, a message for each
# sound so the page can play it, and clean imports, so a team's new my_box.py is always the one that runs.
import importlib
import os
import sys

from .serial import SimSerial
from .simbox import SimBox, TICK

TICK_MS = TICK * 1000
MAX_LATE_MS = 250          # a page that slept (a closed lid) loses that time instead of playing every missed step
# Match the device when student code imports browser-only modules. The browser frame enforces isolation.
NOT_ON_THE_BOX = ("js", "pyodide", "pyodide_js", "_pyodide", "_pyodide_core", "micropip", "urllib", "http", "socket",
                  "subprocess", "ctypes", "webbrowser")


class NotOnTheBox:
    """An import finder that says no to the browser's own modules."""

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in NOT_ON_THE_BOX:
            raise ImportError("no module named '%s'" % name)
        return None


def guard_imports():
    for name in list(sys.modules):
        if name.split(".")[0] in NOT_ON_THE_BOX:
            del sys.modules[name]
    sys.meta_path.insert(0, NotOnTheBox())


class WebSimBox(SimBox):
    """A SimBox that says which sound it plays, and when."""

    def __init__(self, project_text=None, my_box_text=None):
        sys.dont_write_bytecode = True           # two saves in one second must not run the first one's bytecode
        importlib.invalidate_caches()
        super().__init__(project_text, my_box_text, boot=True)
        self.epoch = 0.0                         # the page's clock, in ms, when this box's clock was 0
        self._listen()

    def reboot(self):
        importlib.invalidate_caches()
        super().reboot()
        self._listen()

    def _listen(self):
        engine = self.engine
        # The virtual knob starts where the project last saved its volume.
        self.hw.turn_knob(2, engine.project["volume"])
        play_sound, play_beat = engine.play_sound, engine._play_beat_sounds
        on_the_beat = [False]

        def heard(name):
            play_sound(name)
            recipe = engine.project["sounds"].get(name)
            if recipe is not None:
                due = engine.beat.due_times if on_the_beat[0] else ()
                when = due[0] if len(due) == 1 else self.now * 1000     # the step's own time, not this tick's
                self.link.send({"heard": {"sound": name, "recipe": dict(recipe), "beat": on_the_beat[0],
                                          "at": self.epoch + when, "volume": self.hw.volume,
                                          "echo": dict(self.hw.echo), "dirt": dict(self.hw.dirt)}})

        def beat_sounds(now):
            on_the_beat[0] = True
            try:
                return play_beat(now)
            finally:
                on_the_beat[0] = False

        engine.play_sound = heard
        engine._play_beat_sounds = beat_sounds


class WebBox:
    """What the worker drives: write() is the cable in, step() lets time pass and returns the cable out."""

    def __init__(self, files=None):
        files = files or {}
        texts = [files[name].decode() if name in files else None for name in ("/project.json", "/my_box.py")]
        self.box = WebSimBox(*texts)
        for path, data in files.items():
            if path.startswith("/sounds/") and ".." not in path:
                target = self.box.root + path
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "wb") as f:
                    f.write(data)
        self.port = SimSerial(self.box)
        self._epoch = None

    def write(self, text):
        self.port.write(text)

    def step(self, wall_ms):
        """Catch the box up with the page's clock."""
        now_ms = self.box.now * 1000
        if self.port.mode != "live":             # a save is going on: the engine is stopped, and so is its clock
            self._epoch = None
            return self.port.read()
        if self._epoch is None:
            self._epoch = wall_ms - now_ms
        late = wall_ms - self._epoch - now_ms
        if late > MAX_LATE_MS:
            self._epoch += late - TICK_MS
            late = TICK_MS
        self.box.epoch = self._epoch
        ticks = int(late // TICK_MS)
        if ticks > 0:
            self.port.tick(ticks * TICK)
        out = self.port.read()
        if len(self.box.link.sent) > 500:        # the fake link keeps everything it sent, for tests: let it go here
            del self.box.link.sent[:]
            self.port._sent = 0
        return out
