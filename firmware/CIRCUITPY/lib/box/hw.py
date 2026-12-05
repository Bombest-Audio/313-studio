# Hardware layer: audio out, pads, keys, knobs, sensors, screen, MIDI, add-on scan. CircuitPython only.
# Every optional part is wrapped so a missing or failed sensor logs a line and the box still plays.
# Barebones: a P5 board with only the Pico and the screen plugged in (no DAC, amp, mic or sensors) still runs every
# pad, key, knob and the screen. Sound needs the DAC, or AUDIO_OUT = "pwm" in pins.py and one jumper (see pins.py).
# UNTESTED ON THE P5 BOARD: this is the first bring-up target. Pin names come from pins.py (= pins_pocket.py).
import audiobusio
import audiomixer
import analogio
import digitalio
import gc
import keypad
import supervisor
import synthio
from . import audiobudget
from .addonbudget import AddonBudget
from . import loudness
from . import pins as P
from . import power
from . import serialno
from .clock import edge_time
from .mapping import dirt_settings, steady
from .midiout import wrote_all
from .padmap import pad_from_key
from .rolloff import RollOff

RATE = audiobudget.RATE
# The mixer buffer is two blocks. A block is the room a garbage collection has before the sound drops out, and it is
# also the timing grid: a note can only start when a block starts, so a shorter block gives a tighter beat.
# On stock CircuitPython: 4096 bytes, 46 ms blocks. Counted on the first box (issue #23, docs/research-phase2.md),
# one 200-item list in a team's code made every collection take 27 ms, and 2048 bytes then dropped out 17 times in
# 20 s. 4096 bytes rides that out.
# On the event firmware (firmware/cpfork, FREEZE=1): 2048 bytes, 23 ms blocks. Its collections stay short enough
# (docs/research-phase3a.md). audiobudget.mix_bytes tells the two apart by what the firmware has, not by a version.
# audiobudget.py has the sums; the engine times its collections and says so if one is too long for the block.
# The size cannot be changed while the box runs: the sound card's own buffers have no room to grow then.
LOW_MEMORY_MIX_BUFFER_BYTES = 1024
try:
    MODULE_FILE = __file__         # "box/hw.py" when frozen into the firmware, "/lib/box/hw.py" from the drive
except NameError:
    MODULE_FILE = ""               # unknown: audiobudget then picks the stock size
FN_NAMES = tuple(P.FN_KEYS.keys()) + tuple(P.SHOULDER.keys())     # SOUND PATTERN TEMPO STEP MUTE PLAY SHIFT LIVE
ADDON_NAMES = {"MPR121": "touch", "VL53L0X": "distance", "BME280": "weather", "PN532": "nfc",
               "GAMEPAD": "gamepad", "MAX30102": "heart"}


ROLL_OFF_MS = int(P.ROLL_OFF_S * 1000)    # pins.py is shared with the PCB repo, so it keeps seconds
SENSOR_MS = 20                             # knobs and motion, 50 times a second
GESTURE_MS = 50
SHAKE_MS = 600                             # one shake, then quiet for this long
POWER_MS = 1000                            # look at the power source again this often


class Hardware:
    # Every `now` here is the time in whole ms from the engine's clock (clock.py), never a float.
    def __init__(self, log):
        self.log = log
        self.addons = {}
        self._addon_order = []                # (name, add-on) in a fixed order, for addonbudget.py
        self.addon_budget = AddonBudget(log)
        self.serial = self._read_serial()   # "313-007", or None on a box with no serial burned in
        self._knobs = [0.0, 0.0, 0.0]
        self._knob_state = [(None, None)] * 3     # (smoothed, shown) per knob, for mapping.steady
        self._tilt = (0.0, 0.0)
        self._accel_prev = None
        self._shake_until = 0
        self._now = 0                  # the last poll time, for shaking()
        self._prox = 0.0
        self._light = 0.0
        self._colour = (0.0, 0.0, 0.0)
        self._pressed = set()
        self.roll_off = RollOff(P.LEFT_PADS, P.RIGHT_PADS, ROLL_OFF_MS)
        self._next_sensor = 0
        self._next_gesture = 0
        self._next_power = 0
        self._limit = power.VolumeLimit(P.BATTERY_VOLUME_CAP)
        self._setup_audio()
        self._setup_inputs()
        self._setup_i2c()
        self._setup_midi()

    # ---------- audio ----------
    def _setup_audio(self):
        self.vbus = None
        try:
            self.vbus = digitalio.DigitalInOut(P.VBUS_SENSE)
            self.vbus.direction = digitalio.Direction.INPUT
        except (AttributeError, ValueError, RuntimeError) as e:
            self.log("USB power sense unavailable (%s); assuming USB power" % e)
        # The output first: what it has decides the mixer's size. It only takes memory for its buffers on play().
        self.out = self._make_output()
        self.mixer = self._setup_mixer(audiobudget.mix_bytes(self.out, MODULE_FILE))
        self.synth = synthio.Synthesizer(sample_rate=RATE)
        self.echo = None
        self.dirt = self._make_dirt()
        source = self.dirt if self.dirt else self.synth
        try:
            import audiodelays
            self.echo = audiodelays.Echo(max_delay_ms=500, delay_ms=250, decay=0.3, mix=0.0,
                                         buffer_size=1024, channel_count=1, sample_rate=RATE)
            self.echo.play(source)
            self.mixer.voice[0].play(self.echo)
        except (ImportError, TypeError, ValueError) as e:
            self.log("echo effect unavailable (%s); playing dry" % e)
            self.mixer.voice[0].play(source)
        self._make_send()
        self.loud = self._make_loud()
        self._start_output()
        self.set_volume(0.6)

    def _start_output(self):
        if not self.out:
            return
        if self.loud:
            try:
                self.out.play(self.loud)
                return
            except (RuntimeError, MemoryError) as e:
                self.log("loud output could not start (%s); trying the mixer directly" % e)
                self.loud = None
            gc.collect()
        try:
            self.out.play(self.mixer)
        except (RuntimeError, MemoryError) as e:
            # The sound card needs its own buffers. Keep the pads, keys, knobs and screen running without it.
            self.log("audio out could not start (%s); the box runs silent" % e)
            self.out = None

    def _setup_mixer(self, preferred):
        # Mixer voices: 0 = synth through effects, 1 = recorded clips, 2 = the optional effect send.
        # preferred: the normal buffer size for the selected firmware.
        self.mixer_bytes = preferred
        try:
            return self._make_mixer(loudness.MIXER_VOICES, preferred)
        except MemoryError:
            pass
        # CircuitPython allocates mixer buffers without running garbage collection.
        gc.collect()
        try:
            return self._make_mixer(2, preferred)
        except MemoryError:
            pass
        gc.collect()
        mixer = self._make_mixer(2, LOW_MEMORY_MIX_BUFFER_BYTES)
        self.mixer_bytes = LOW_MEMORY_MIX_BUFFER_BYTES
        self.log("audio buffer reduced (low memory); sound may click during playback")
        return mixer

    @staticmethod
    def _make_mixer(voices, buffer_bytes):
        return audiomixer.Mixer(voice_count=voices, sample_rate=RATE, channel_count=1,
                                bits_per_sample=16, samples_signed=True, buffer_size=buffer_bytes)

    def _make_send(self):
        """The effect send's own path: a second synth into a second echo that passes only the repeats (mix 1.0).
        The engine plays a quieter copy of a sound here when that sound has a send (fxsend.py), so the sound gets
        echo of its own on top of the echo the FX knob puts on everything. If it can't be built the box plays
        without it: send_synth stays None and the engine skips the copy.
        UNTESTED BY EAR: the first board has no DAC. It is built and run there, but nobody has heard it."""
        self.send_synth = self.send_echo = None
        if len(self.mixer.voice) < 3:
            self.log("effect send unavailable (no memory for its mixer voice); sounds play without their own echo")
            return
        try:
            import audiodelays
            echo = audiodelays.Echo(max_delay_ms=500, delay_ms=250, decay=0.3, mix=1.0,
                                    buffer_size=1024, channel_count=1, sample_rate=RATE)
            synth = synthio.Synthesizer(sample_rate=RATE)
            echo.play(synth)
            self.mixer.voice[2].play(echo)
            self.send_synth, self.send_echo = synth, echo
        except (ImportError, AttributeError, TypeError, ValueError, RuntimeError, MemoryError) as e:
            self.log("effect send unavailable (%s); sounds play without their own echo" % e)

    def _make_output(self):
        """I2S to the PCM5102A DAC (normal), or PWM on one pin for a board without the DAC. Missing: run silent,
        so the pads, keys, knobs and screen still work."""
        mode = getattr(P, "AUDIO_OUT", "i2s")
        try:
            if mode == "pwm":
                import audiopwmio
                return audiopwmio.PWMAudioOut(P.PWM_AUDIO)
            return audiobusio.I2SOut(bit_clock=P.I2S_BCK, word_select=P.I2S_LRCK, data=P.I2S_DIN)
        except (ImportError, AttributeError, ValueError, RuntimeError) as e:
            self.log("audio out (%s) unavailable: %s; the box runs silent" % (mode, e))
            return None

    def _make_dirt(self):
        """Drive, then lo-fi, between the synth and the echo: two Distortion stages, because one stage has one mode.
        Returns the last stage (what the echo plays), or None. If the build has no audiofilters.Distortion, or it
        rejects these settings, the box plays clean."""
        self._shape = self._crush = None
        try:
            import audiofilters

            mode = audiofilters.DistortionMode
            self._shape = audiofilters.Distortion(mode=mode.WAVESHAPE, mix=0.0, buffer_size=1024,
                                                  channel_count=1, sample_rate=RATE)
            self._crush = audiofilters.Distortion(mode=mode.LOFI, mix=0.0, buffer_size=1024,
                                                  channel_count=1, sample_rate=RATE)
            self._shape.play(self.synth)
            self._crush.play(self._shape)
            return self._crush
        except (ImportError, AttributeError, TypeError, ValueError, RuntimeError) as e:
            self.log("drive and lo-fi unavailable (%s); playing clean" % e)
            self._shape = self._crush = None
            return None

    def _make_loud(self):
        """The last stage before the sound card: a boost (the box volume) and a soft clip, so the box can play loud
        and a busy beat rounds off instead of clipping hard. loudness.py has the sums. Returns the stage, or None:
        then the mixer plays straight out and its voice levels carry the volume, as before this stage."""
        try:
            import audiofilters

            loud = audiofilters.Distortion(mode=audiofilters.DistortionMode.WAVESHAPE, drive=0.0, soft_clip=True,
                                           pre_gain=loudness.FLOOR_DB, post_gain=0.0, mix=1.0,
                                           buffer_size=self.mixer_bytes, channel_count=1, sample_rate=RATE)
            loud.play(self.mixer)
            return loud
        except (ImportError, AttributeError, TypeError, ValueError, RuntimeError, MemoryError) as e:
            self.log("loud stage unavailable (%s); the volume tops out lower" % e)
            return None

    def set_dirt(self, drive=0.0, crush=0.0):
        """fx.drive and fx.crush, 0..1 each. mapping.dirt_settings says what each one does to its stage."""
        if not self.dirt:
            return
        shape, lofi = dirt_settings(drive, crush)
        try:
            self._shape.drive, self._shape.mix = shape
            self._crush.drive, self._crush.mix = lofi
        except (AttributeError, TypeError, ValueError) as e:
            self.log("drive and lo-fi setting refused (%s)" % e)   # keep the stages: they still pass the sound

    def record_samples(self):
        """Record SAMPLES from the PDM mic. Returns an array('H') of raw samples, or None if the mic is missing.
        Untested on the board until bring-up. The main loop stops for about two seconds while this runs."""
        try:
            from array import array
            from . import mic
            pdm = audiobusio.PDMIn(P.PDM_CLK, P.PDM_DATA, sample_rate=mic.RATE, bit_depth=16)
            buffer = array("H", [0] * mic.SAMPLES)
            pdm.record(buffer, len(buffer))
            pdm.deinit()
            return buffer
        except (ImportError, AttributeError, TypeError, ValueError, RuntimeError, OSError) as e:
            self.log("microphone unavailable (%s)" % e)
            return None

    def on_usb_power(self):
        """True on USB power, False on batteries (power.py says how the two readings are weighed)."""
        try:
            import supervisor
            talking = supervisor.runtime.usb_connected
        except (ImportError, AttributeError):
            talking = False
        return power.on_usb(None if self.vbus is None else self.vbus.value, talking)

    def set_volume(self, v):
        self._limit.power(self.on_usb_power())
        self._send_level(self._limit.ask(v))

    def _send_level(self, level):
        """level 0..1, after the battery cap. With the loud stage it sets the boost; the mixer keeps its headroom."""
        has_loud = bool(self.loud)
        if has_loud:
            try:
                self.loud.pre_gain = loudness.pre_gain_db(level)
            except (AttributeError, TypeError, ValueError) as e:
                self.log("volume setting refused (%s)" % e)
        voice_level = loudness.voice_level(has_loud, level)
        for voice in self.mixer.voice:
            voice.level = voice_level

    def _check_power(self):
        """The box may have been plugged in or unplugged: put the battery volume cap on or take it off."""
        level = self._limit.power(self.on_usb_power())
        if level is not None:
            self._send_level(level)

    def set_echo(self, mix=None, time_ms=None, feedback=None):
        if self.send_echo:                 # the send's echo keeps time with the main one. Its mix stays all echo
            if time_ms is not None:
                self.send_echo.delay_ms = time_ms
            if feedback is not None:
                self.send_echo.decay = feedback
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

    def play_send(self, notes):
        """Play a sound's copy into the effect send (see _make_send)."""
        self.send_synth.press(notes)

    def release_send(self, notes):
        self.send_synth.release(notes)

    def play_clip(self, path):
        try:
            import audiocore
            self._clip_file = open(path, "rb")
            self.mixer.voice[1].play(audiocore.WaveFile(self._clip_file))
        except (OSError, ValueError, RuntimeError, MemoryError) as e:    # ValueError: not a WAV, or not the mixer's rate
            self.log("clip %s: %s" % (path, e))

    # ---------- pads, keys, knobs ----------
    def _setup_inputs(self):
        self.pad_matrix = keypad.KeyMatrix(P.MATRIX_ROWS, P.MATRIX_COLS, columns_to_anodes=True, interval=0.005)
        pins = list(P.FN_KEYS.values()) + list(P.SHOULDER.values())
        self.keys = keypad.Keys(pins, value_when_pressed=False, pull=True, interval=0.01)
        self.knob_pins = [analogio.AnalogIn(p) for p in P.KNOBS]
        self._read_knobs()             # a real position before the first pass: knob 3 sets the volume from it

    def pad_pressed(self, n):
        return n in self._pressed

    def knob(self, i):
        return self._knobs[i]

    def _read_knobs(self):
        for i, k in enumerate(self.knob_pins):
            raw = 1.0 - max(0.0, min(1.0, k.value / 65535 * 3.3 / P.ADC_REF_V))   # flip if the pots run backwards
            ema, shown = steady(self._knob_state[i][0], self._knob_state[i][1], raw)
            self._knob_state[i] = (ema, shown)
            self._knobs[i] = shown

    # ---------- sensors ----------
    def _setup_i2c(self):
        self.i2c = None
        self.motion = None
        self.gesture = None
        self.display = None
        try:
            import busio
            import displayio
            displayio.release_displays()   # a soft reload leaves the last screen holding GP2/GP3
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
        for chip, addr in P.I2C_ADDONS.items():
            if addr not in found:
                continue
            name = ADDON_NAMES.get(chip, chip.lower())
            if name == "distance" and not self._start_distance(addr):
                continue
            from . import addonread
            self.addons[name] = addonread.make(name, addr, self.log)
        if self.addons:
            self._bus = _Bus(self.i2c)
            self._addon_order = list(self.addons.items())
            self.log("add-ons: " + ", ".join(self.addons))

    def _start_distance(self, addr):
        # Calibrate during boot. Once the engine starts, poll the ready bit without waiting.
        try:
            from adafruit_vl53l0x import VL53L0X
            sensor = VL53L0X(self.i2c, address=addr, io_timeout_s=0.1)
            sensor.start_continuous()
        except (ImportError, OSError, RuntimeError, ValueError) as e:
            self.log("distance add-on could not start (%s); check the library and press Run" % e)
            return False
        return True

    def tick_addons(self, clock, next_step_at):
        """Give the add-ons teams read their next short I2C steps, as many as fit before the next beat step
        (addonbudget.py). The engine calls this after the steps that were due have played. clock(): the engine's ms.
        next_step_at: when the next step plays, or None with no beat. If the screen has the bus, skip this pass.
        UNTESTED ON HARDWARE: no add-on has been plugged into a box yet."""
        if not self._addon_order or not self.addon_budget.has_work(self._addon_order, clock()):
            return
        if not self.i2c.try_lock():
            return
        try:
            self.addon_budget.run(self._addon_order, self._bus, clock, next_step_at)
        finally:
            self.i2c.unlock()

    def _read_serial(self):
        """The serial in the chip's one-time memory. CircuitPython 10.3.2's memorymap lets this address through only
        because its range check is loose (read on box 1, Nov 25 2026). A firmware that refuses it is a box with no
        serial, not a broken box."""
        try:
            import memorymap
            return serialno.decode(bytes(memorymap.AddressRange(start=serialno.RAW_ADDRESS,
                                                                length=serialno.RAW_BYTES)[0:serialno.RAW_BYTES]))
        except Exception as e:  # noqa: BLE001 (hardware)
            self.log("no serial number: %s" % e)
            return None

    def built_in_sensors(self):
        """The built-in sensors that answered at start, for the app's hello: "motion" (tilt, shake, tap) and "hand"
        (swipes, hand distance, colour). Empty on a box with neither fitted."""
        found = []
        if self.motion is not None:
            found.append("motion")
        if self.gesture is not None:
            found.append("hand")
        return found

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
        return self._now < self._shake_until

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
                    self._shake_until = now + SHAKE_MS
                    events.append(("shake",))
                self._accel_prev = mag
            except OSError:
                pass
        if self.gesture:
            try:
                self._prox = self.gesture.proximity / 255.0
                if now >= self._next_gesture:
                    self._next_gesture = now + GESTURE_MS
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
        """Return input events: ("pad", n, down, at), ("key", name, down, at), ("swipe", dir), ("shake",).
        `at` is when the pad or key really moved, in the engine's time: the loop may be reading it late."""
        self._now = now
        events = []
        ticks = supervisor.ticks_ms()
        ev = self.pad_matrix.events.get()
        while ev:
            n = pad_from_key(ev.key_number)        # the matrix counts from the top-left, the box from the bottom-left
            at = edge_time(now, ticks, ev.timestamp)
            if ev.pressed:
                # Judged by when it was pressed: two presses read late are not "at once".
                if not self.roll_off.brushed(n, at, self._pressed):
                    self._pressed.add(n)
                    events.append(("pad", n, True, at))
            else:
                if n in self._pressed:
                    self._pressed.discard(n)
                    events.append(("pad", n, False, at))
            ev = self.pad_matrix.events.get()
        ev = self.keys.events.get()
        while ev:
            events.append(("key", FN_NAMES[ev.key_number], ev.pressed, edge_time(now, ticks, ev.timestamp)))
            ev = self.keys.events.get()
        lost_pads = self._overflowed(self.pad_matrix.events)       # both are asked (and cleared) every time:
        lost_keys = self._overflowed(self.keys.events)             # an "or" would skip the second one
        if lost_pads or lost_keys:
            self._pressed = set()                  # some presses or releases were dropped: start from "all up"
            events.append(("lost_input",))
        if now >= self._next_sensor:
            self._next_sensor = now + SENSOR_MS
            self._read_knobs()
            self._read_sensors(now, events)
        if now >= self._next_power:
            self._next_power = now + POWER_MS
            self._check_power()
        return events

    @staticmethod
    def _overflowed(queue):
        """Did this keypad event queue fill up and drop events? Clears the mark so it is reported once."""
        if not queue.overflowed:
            return False
        queue.clear_overflow()
        return True

    # ---------- MIDI ----------
    def _setup_midi(self):
        self._midi_out = None
        try:
            import usb_midi
            self._midi_out = usb_midi.ports[1]
        except (ImportError, IndexError):
            pass

    def midi_send(self, status, a, b, channel=1):
        """Write one MIDI message to the computer. Raises OSError if there is no USB MIDI port or the write fails,
        so the sender (midiout.py) knows the message did not go out and can say so."""
        if not self._midi_out:
            raise OSError("no USB MIDI port")
        data = bytes([status | ((channel - 1) & 0x0F), a & 0x7F, b & 0x7F])
        if not wrote_all(self._midi_out.write(data), len(data)):       # write() returns a count, it does not raise
            raise OSError("the computer is not taking MIDI")


class _Bus:
    """The I2C transfers addonread.py's drivers use. The caller (tick_addons) holds the bus lock. A chip that does
    not answer raises OSError, which the driver catches."""

    def __init__(self, i2c):
        self.i2c = i2c

    def write(self, addr, data):
        self.i2c.writeto(addr, data)

    def read(self, addr, n):
        buf = bytearray(n)
        self.i2c.readfrom_into(addr, buf)
        return buf

    def write_read(self, addr, data, n):
        """Write a register number, then read n bytes from there (a repeated start, no stop in between)."""
        buf = bytearray(n)
        self.i2c.writeto_then_readfrom(addr, data, buf)
        return buf
