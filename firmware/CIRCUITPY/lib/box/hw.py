# Hardware layer: audio out, pads, keys, knobs, sensors, screen, MIDI, add-on scan. CircuitPython only.
# Every optional part is wrapped so a missing or failed sensor logs a line and the box still plays.
# UNTESTED ON THE P5 BOARD: this is the first bring-up target. Pin names come from pins.py (= pins_pocket.py).
import time
import audiobusio
import audiomixer
import analogio
import digitalio
import keypad
import synthio
from . import pins as P

RATE = 22050
FN_NAMES = tuple(P.FN_KEYS.keys()) + tuple(P.SHOULDER.keys())     # SOUND PATTERN TEMPO STEP MUTE PLAY SHIFT LIVE
ADDON_NAMES = {"MPR121": "touch", "VL53L0X": "distance", "BME280": "weather", "PN532": "nfc",
               "GAMEPAD": "gamepad", "MAX30102": "heart"}


class Hardware:
    def __init__(self, log):
        self.log = log
        self.addons = {}
        self._knobs = [0.0, 0.0, 0.0]
        self._tilt = (0.0, 0.0)
        self._accel_prev = None
        self._shake_until = 0
        self._prox = 0.0
        self._light = 0.0
        self._colour = (0.0, 0.0, 0.0)
        self._pressed = set()
        self._last_hit = {}            # pad -> time, for the roll-off rule
        self._next_sensor = 0
        self._next_gesture = 0
        self._setup_audio()
        self._setup_inputs()
        self._setup_i2c()
        self._setup_midi()

    # ---------- audio ----------
    def _setup_audio(self):
        self.vbus = digitalio.DigitalInOut(P.VBUS_SENSE)
        self.vbus.direction = digitalio.Direction.INPUT
        self.i2s = audiobusio.I2SOut(bit_clock=P.I2S_BCK, word_select=P.I2S_LRCK, data=P.I2S_DIN)
        self.mixer = audiomixer.Mixer(voice_count=2, sample_rate=RATE, channel_count=1,
                                      bits_per_sample=16, samples_signed=True, buffer_size=1024)
        self.synth = synthio.Synthesizer(sample_rate=RATE)
        self.echo = None
        try:
            import audiodelays
            self.echo = audiodelays.Echo(max_delay_ms=500, delay_ms=250, decay=0.3, mix=0.0,
                                         buffer_size=1024, channel_count=1, sample_rate=RATE)
            self.echo.play(self.synth)
            self.mixer.voice[0].play(self.echo)
        except (ImportError, TypeError, ValueError) as e:
            self.log("echo effect unavailable (%s); playing dry" % e)
            self.mixer.voice[0].play(self.synth)
        self.i2s.play(self.mixer)
        self.set_volume(0.6)

    def on_usb_power(self):
        return self.vbus.value

    def set_volume(self, v):
        cap = 1.0 if self.on_usb_power() else P.BATTERY_VOLUME_CAP
        self.mixer.voice[0].level = max(0.0, min(1.0, v)) * cap
        self.mixer.voice[1].level = max(0.0, min(1.0, v)) * cap

    def set_echo(self, mix=None, time_ms=None, feedback=None):
        if not self.echo:
            return
        if mix is not None:
            self.echo.mix = mix
        if time_ms is not None:
            self.echo.delay_ms = time_ms
        if feedback is not None:
            self.echo.decay = feedback

    def play_notes(self, notes):
        self.synth.press(notes)          # sustain is 0, so each hit decays by itself

    def release_notes(self, notes):
        self.synth.release(notes)

    def play_clip(self, path):
        try:
            import audiocore
            self._clip_file = open(path, "rb")
            self.mixer.voice[1].play(audiocore.WaveFile(self._clip_file))
        except OSError as e:
            self.log("clip %s: %s" % (path, e))

    # ---------- pads, keys, knobs ----------
    def _setup_inputs(self):
        self.pad_matrix = keypad.KeyMatrix(P.MATRIX_ROWS, P.MATRIX_COLS, columns_to_anodes=True, interval=0.005)
        pins = list(P.FN_KEYS.values()) + list(P.SHOULDER.values())
        self.keys = keypad.Keys(pins, value_when_pressed=False, pull=True, interval=0.01)
        self.knob_pins = [analogio.AnalogIn(p) for p in P.KNOBS]

    def pad_pressed(self, n):
        return n in self._pressed

    def knob(self, i):
        return self._knobs[i]

    def _read_knobs(self):
        for i, k in enumerate(self.knob_pins):
            raw = k.value / 65535 * 3.3 / P.ADC_REF_V
            self._knobs[i] = 1.0 - max(0.0, min(1.0, raw))   # flip if the board's pots run the other way

    # ---------- sensors ----------
    def _setup_i2c(self):
        self.i2c = None
        self.motion = None
        self.gesture = None
        self.display = None
        try:
            import busio
            self.i2c = busio.I2C(P.SCL, P.SDA, frequency=400000)
        except Exception as e:  # noqa: BLE001 (hardware)
            self.log("I2C bus failed: %s" % e)
            return
        found = self._scan()
        try:
            from adafruit_lsm6ds.lsm6dsox import LSM6DSOX
            self.motion = LSM6DSOX(self.i2c, address=P.I2C_BUILT_IN["LSM6DSOX"])
        except Exception as e:  # noqa: BLE001
            self.log("motion sensor missing: %s" % e)
        try:
            from adafruit_apds9960.apds9960 import APDS9960
            self.gesture = APDS9960(self.i2c)
            self.gesture.enable_proximity = True
            self.gesture.enable_gesture = True
            self.gesture.enable_color = True
        except Exception as e:  # noqa: BLE001
            self.log("gesture sensor missing: %s" % e)
        for name, addr in P.I2C_ADDONS.items():
            if addr in found:
                self.addons[ADDON_NAMES.get(name, name.lower())] = addr   # a team's code opens the driver
        if self.addons:
            self.log("add-ons: " + ", ".join(self.addons))

    def _scan(self):
        while not self.i2c.try_lock():
            pass
        try:
            return set(self.i2c.scan())
        finally:
            self.i2c.unlock()

    def tilt(self):
        return self._tilt

    def shaking(self):
        return time.monotonic() < self._shake_until

    def proximity(self):
        return self._prox

    def light(self):
        return self._light

    def colour(self):
        return self._colour

    def _read_sensors(self, now, events):
        if self.motion:
            try:
                ax, ay, az = self.motion.acceleration
                g = 9.81
                self._tilt = (max(-1.0, min(1.0, ax / g)), max(-1.0, min(1.0, ay / g)))
                mag = (ax * ax + ay * ay + az * az) ** 0.5
                if self._accel_prev is not None and abs(mag - self._accel_prev) > 1.5 * g and now > self._shake_until:
                    self._shake_until = now + 0.6
                    events.append(("shake",))
                self._accel_prev = mag
            except OSError:
                pass
        if self.gesture:
            try:
                self._prox = self.gesture.proximity / 255.0
                if now >= self._next_gesture:
                    self._next_gesture = now + 0.05
                    g = self.gesture.gesture()           # 0 none, 1 up, 2 down, 3 left, 4 right
                    if g:
                        events.append(("swipe", ("up", "down", "left", "right")[g - 1]))
                if self.gesture.color_data_ready:
                    r, gr, b, c = self.gesture.color_data
                    self._light = min(1.0, c / 4000.0)
                    total = max(r + gr + b, 1)
                    self._colour = (r / total, gr / total, b / total)
            except OSError:
                pass

    # ---------- polling ----------
    def poll(self, now):
        """Return input events: ("pad", n, down), ("key", name, down), ("swipe", dir), ("shake",)."""
        events = []
        ev = self.pad_matrix.events.get()
        while ev:
            n = ev.key_number
            if ev.pressed:
                if not self._rolled_off(n, now):
                    self._pressed.add(n)
                    events.append(("pad", n, True))
            else:
                if n in self._pressed:
                    self._pressed.discard(n)
                    events.append(("pad", n, False))
            ev = self.pad_matrix.events.get()
        ev = self.keys.events.get()
        while ev:
            events.append(("key", FN_NAMES[ev.key_number], ev.pressed))
            ev = self.keys.events.get()
        if now >= self._next_sensor:
            self._next_sensor = now + 0.02
            self._read_knobs()
            self._read_sensors(now, events)
        return events

    def _rolled_off(self, n, now):
        """Ignore a neighbour pad in the same thumb half within ROLL_OFF_S (P5 firmware rule)."""
        half = P.LEFT_PADS if n in P.LEFT_PADS else P.RIGHT_PADS
        for other in half:
            if other != n and other in self._pressed and now - self._last_hit.get(other, -1) < P.ROLL_OFF_S:
                return True
        self._last_hit[n] = now
        return False

    # ---------- MIDI ----------
    def _setup_midi(self):
        self._midi_out = None
        try:
            import usb_midi
            self._midi_out = usb_midi.ports[1]
        except (ImportError, IndexError):
            pass

    def midi_send(self, status, a, b, channel=1):
        if self._midi_out:
            self._midi_out.write(bytes([status | ((channel - 1) & 0x0F), a & 0x7F, b & 0x7F]))
