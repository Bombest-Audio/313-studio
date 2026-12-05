# The same interface as lib/box/hw.py Hardware, but nothing real is touched. Tests and the live bridge use the
# press_* and turn_* methods the way a person would use the box; everything the engine does to the box is recorded.
from box import addonread
from box.addonbudget import AddonBudget
from box.rolloff import RollOff

from .fake_synthio import Synthesizer

LEFT_PADS = tuple(r * 4 + c for r in range(4) for c in (0, 1))      # the thumb halves, as in lib/box/pins.py
RIGHT_PADS = tuple(r * 4 + c for r in range(4) for c in (2, 3))
ROLL_OFF_MS = 25


class FakeHardware:
    def __init__(self):
        self.i2c = None                       # no screen: the engine skips the display
        self.addons = {}
        self.addon_budget = AddonBudget()
        self.addon_bus = None                 # a test can give the add-ons a bus (a fake one); none by default
        self.sensors = []                     # built-in sensors hello reports: none, as the app cannot tilt this box
        self.serial = None          # the pretend box has no chip to burn a serial into
        self.synth = Synthesizer()
        self.usb_power = True
        self.volume = None
        self.mixer_bytes = 4096               # the mixer buffer in use (hw.MIX_BUFFER_BYTES on the box)
        self.echo = {}
        self.dirt = {}
        self.send_synth = Synthesizer()       # the echo path's own synth (None on a box without one)
        self.sent = []                        # lists of notes played into the echo path (the effect send)
        self.send_released = []
        self.played = []                      # lists of notes the engine played
        self.released = []
        self.clips = []
        self.midi = []                        # (status, note, velocity, channel)
        self.mic_samples = None               # what record_samples() returns
        self.clock = None                     # set by SimBox: stamps each pad and key edge, as keypad does on the box
        self._events = []
        self._pressed = set()
        self.roll_off = RollOff(LEFT_PADS, RIGHT_PADS, ROLL_OFF_MS)   # the same rule as the real pads
        self._knobs = [0.5, 0.5, 0.5]
        self._tilt = (0.0, 0.0)
        self._proximity = 0.0
        self._light = 0.5
        self._shaking = False

    # ----- what a person does -----
    def _edge(self, kind, which, down):
        """Queue a pad or key edge. With a clock it carries the time it happened, like the real hardware's events."""
        event = (kind, which, down)
        self._events.append(event + (self.clock(),) if self.clock else event)

    def press_pad(self, n):
        # Without a clock there is no "a moment later", so nothing can be a brush.
        if self.clock and self.roll_off.brushed(n, self.clock(), self._pressed):
            return                             # ignored, as hw.poll does: no press, and no release later
        self._pressed.add(n)
        self._edge("pad", n, True)

    def release_pad(self, n):
        if n in self._pressed:
            self._pressed.discard(n)
            self._edge("pad", n, False)

    def press_key(self, name):
        self._edge("key", name, True)

    def release_key(self, name):
        self._edge("key", name, False)

    def swipe(self, direction):
        self._events.append(("swipe", direction))

    def shake(self):
        self._events.append(("shake",))

    def turn_knob(self, index, value):
        self._knobs[index] = value

    def tilt_to(self, x, y):
        self._tilt = (x, y)

    def hand_at(self, distance):
        self._proximity = distance

    def plug_in(self, addon):
        """The real driver, never given the bus: its reads say "no reading yet" (None, or an empty list)."""
        self.addons[addon] = addonread.make(addon, 0x00, lambda message: None)

    # ----- what the engine asks for (same names as hw.py) -----
    def poll(self, now):
        events, self._events = self._events, []
        return events

    def tick_addons(self, clock, next_step_at):
        """As hw.py: the add-ons' I2C steps that fit before the next beat step. Nothing without a bus."""
        if self.addon_bus is None:
            return
        order = list(self.addons.items())
        if self.addon_budget.has_work(order, clock()):
            self.addon_budget.run(order, self.addon_bus, clock, next_step_at)

    def built_in_sensors(self):
        return list(self.sensors)

    def on_usb_power(self):
        return self.usb_power

    def set_volume(self, v):
        self.volume = v

    def set_echo(self, mix=None, time_ms=None, feedback=None):
        self.echo.update(mix=mix, time_ms=time_ms, feedback=feedback)

    def set_dirt(self, drive=0.0, crush=0.0):
        self.dirt.update(drive=drive, crush=crush)

    def play_notes(self, notes):
        self.played.append(notes)

    def release_notes(self, notes):
        self.released.append(notes)

    def play_send(self, notes):
        self.sent.append(notes)

    def release_send(self, notes):
        self.send_released.append(notes)

    def play_clip(self, path):
        self.clips.append(path)

    def midi_send(self, status, note, velocity, channel):
        self.midi.append((status, note, velocity, channel))

    def record_samples(self):
        return self.mic_samples

    def pad_pressed(self, n):
        return n in self._pressed

    def knob(self, i):
        return self._knobs[i]

    def tilt(self):
        return self._tilt

    def shaking(self):
        return self._shaking

    def proximity(self):
        return self._proximity

    def light(self):
        return self._light

    def colour(self):
        return (0, 0, 0)
