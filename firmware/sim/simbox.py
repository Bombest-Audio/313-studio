# A whole pretend box: the real engine, fake hardware, and a temporary folder standing in for the box's disk.
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CIRCUITPY = os.path.join(os.path.dirname(HERE), "CIRCUITPY")
if os.path.join(CIRCUITPY, "lib") not in sys.path:
    sys.path.insert(0, os.path.join(CIRCUITPY, "lib"))

from . import fake_synthio  # noqa: E402

fake_synthio.install()

from box import api, hooks  # noqa: E402
from box.engine import Engine  # noqa: E402

from .fake_display import FakeDisplay  # noqa: E402
from .fake_hardware import FakeHardware  # noqa: E402
from .fake_link import FakeLink  # noqa: E402

TICK = 0.01        # seconds of pretend time per tick
KIT = os.path.join(CIRCUITPY, "sounds", "kit")   # the drum kit the real box ships with
KEY_NAMES = ("SOUND", "PATTERN", "TEMPO", "STEP", "MUTE", "PLAY", "SHIFT", "LIVE")
PAD_COUNT = 16
KNOB_COUNT = 3


class SimBox:
    def __init__(self, project_text=None, my_box_text=None, boot=False, kit=KIT):
        """boot=True puts splash.bin on the pretend disk, so the engine plays the boot animation like the real box.
        kit: a folder with kit.json and its tables, put on the pretend disk as /sounds/kit (None: no kit)."""
        self.root = tempfile.mkdtemp(prefix="simbox-")
        self.disk(project_text, "project.json")
        self.disk(my_box_text, "my_box.py")
        if kit and os.path.isdir(kit):
            os.makedirs(os.path.join(self.root, "sounds"), exist_ok=True)
            target = os.path.join(self.root, "sounds", "kit")
            try:
                os.symlink(os.path.abspath(kit), target)     # read only by the engine, so a link will do
            except (OSError, NotImplementedError):
                shutil.copytree(kit, target)
        if boot:
            shutil.copy(os.path.join(CIRCUITPY, "splash.bin"), os.path.join(self.root, "splash.bin"))
        sys.path.insert(0, self.root)
        self.hw = FakeHardware()
        self.hw.clock = self.now_ms
        self.link = FakeLink()
        self.display = FakeDisplay()
        self.now = 0.0                 # pretend seconds since power-on (tests think in seconds)
        self.engine = Engine(hardware=self.hw, link=self.link, root=self.root, clock=self.now_ms, display=self.display)

    def now_ms(self):
        """The pretend time as the engine sees it: whole ms, like clock.py on the box."""
        return int(round(self.now * 1000))

    def disk(self, text, name):
        """Put a file on the pretend disk. None copies the starter file the real box ships with."""
        target = os.path.join(self.root, name)
        if text is None:
            shutil.copy(os.path.join(CIRCUITPY, name), target)
        else:
            with open(target, "w") as f:
                f.write(text)

    def read_disk(self, name):
        with open(os.path.join(self.root, name), "rb") as f:
            return f.read()

    def run(self, seconds):
        """Let the box run for this many pretend seconds."""
        for _ in range(max(1, int(round(seconds / TICK)))):
            self.now += TICK
            self.engine.tick(self.now_ms())

    def send(self, **command):
        """Send a live-link command, like the app does, and let the box react."""
        self.link.command(command)
        self.run(TICK)

    def hand(self, action):
        """Do what a person's hand does on the box: {"pad": 3, "on": true}, {"key": "PLAY", "on": false} or
        {"knob": 0, "v": 0.7}. Anything that is not one of these is ignored, so a typo cannot hurt the engine."""
        if not isinstance(action, dict):
            return
        pressed = action.get("on") is True
        pad, key, knob = action.get("pad"), action.get("key"), action.get("knob")
        if isinstance(pad, int) and not isinstance(pad, bool) and 0 <= pad < PAD_COUNT:
            (self.hw.press_pad if pressed else self.hw.release_pad)(pad)
        elif key in KEY_NAMES:
            (self.hw.press_key if pressed else self.hw.release_key)(key)
        elif isinstance(knob, int) and not isinstance(knob, bool) and 0 <= knob < KNOB_COUNT:
            value = action.get("v")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                self.hw.turn_knob(knob, min(1.0, max(0.0, float(value))))

    def reboot(self):
        """Soft reboot, like Ctrl-D at the REPL: the engine starts again from the files on the pretend disk."""
        sys.modules.pop("my_box", None)
        hooks.reset()
        self.hw = FakeHardware()
        self.hw.clock = self.now_ms
        self.link = FakeLink()
        self.display = FakeDisplay()
        self.engine = Engine(hardware=self.hw, link=self.link, root=self.root, clock=self.now_ms, display=self.display)

    def close(self):
        if self.root in sys.path:
            sys.path.remove(self.root)
        sys.modules.pop("my_box", None)
        hooks.reset()
        api.bind(None)                 # box.* goes back to doing nothing, so later tests see no stale engine
        shutil.rmtree(self.root, ignore_errors=True)
