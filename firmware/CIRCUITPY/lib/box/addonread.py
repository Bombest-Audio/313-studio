# Small drivers for the plug-in sensors on the STEMMA QT port: box.addons["touch"], ["distance"], ["weather"],
# ["gamepad"], ["heart"], ["nfc"]. Pure: the bytes to send and how to read the bytes that come back. The I2C bus
# itself is hw.py's (Hardware.tick_addons hands each driver a small bus object), so this file runs on CPython.
#
# How a read works: a team's call (touched(), mm(), ...) never touches the bus. It returns the last value and marks
# the add-on as wanted. After the beat steps that are due have played, the engine has hw.py give wanted add-ons a tick
# each, as many as fit before the next beat step (addonbudget.py). A tick does at most three short I2C transfers,
# with no software wait loops, and comes no sooner than the add-on's INTERVAL. A chip that needs setting up gets one
# setup write per tick first. Until the first reading arrives, a read gives None, an empty list, or (0.0, 0.0).
# If the chip stops answering, the value is cleared, one line is logged, and setup starts again a second
# later. Reconnecting the distance sensor requires pressing Run to repeat calibration.
#
# UNTESTED ON HARDWARE: none of these parts has been on the bench yet. The register maths is checked against the
# datasheets with made-up bytes in firmware/tests/test_addonread.py. Simplifications are named on each class.

RETRY_MS = 1000


def _s16(lo, hi):
    v = lo | (hi << 8)
    return v - 65536 if v & 0x8000 else v


def _s8(v):
    return v - 256 if v & 0x80 else v


class Addon:
    """One plugged-in add-on. Truthy, so `if box.addons["touch"]:` still means "it is plugged in"."""
    NAME = "add-on"
    INTERVAL = 20             # ms between reads once it is set up
    SETUP = ()                # register writes (bytes), one per tick, before the first read
    RESET_MS = 0              # wait after the first setup write when it resets the sensor

    def __init__(self, addr, log):
        self.addr = addr
        self.wanted = False
        self._log = log
        self._setup = 0
        self._next = 0
        self._told = False

    def ready(self, now):
        """True if a tick now would use the bus: a team has read it and its next step is due."""
        return self.wanted and now >= self._next

    def tick(self, now, bus):
        """One short step: a setup write, or a read. Never raises: a fault here would stop the whole box."""
        if not self.wanted or now < self._next:
            return
        try:
            if self._setup < len(self.SETUP):
                if self._configure(bus) is False:
                    self._next = now + self.INTERVAL
                    return
                self._setup += 1
                if self._setup == 1:
                    self._reset_at = now
                    self._next = now + self.RESET_MS
                return
            self._next = now + self.INTERVAL
            if self.read(bus, now) is not False:
                self._told = False
        except Exception as e:  # noqa: BLE001 (a sensor that stops answering raises OSError; anything else is a bug)
            self.forget()
            self._setup = 0
            self._next = now + RETRY_MS
            if not self._told:
                self._told = True
                self._log("%s add-on stopped answering (%s); trying again every second" % (self.NAME, e))

    def _configure(self, bus):
        bus.write(self.addr, self.SETUP[self._setup])

    def read(self, bus, now):
        pass

    def forget(self):
        pass


class Touch(Addon):
    """MPR121 capacitive touch, 12 electrodes. touched() -> list of electrode numbers 0-11.
    Setup is Adafruit's MPR121 defaults (touch 12, release 6). Not tuned for any particular pad size."""
    NAME = "touch"
    SETUP = (
        bytes((0x80, 0x63)),                                   # soft reset (leaves it stopped)
        bytes((0x5E, 0x00)),                                   # ECR: stop, so the rest can be written
        bytes([0x41] + [12, 6] * 12),                          # touch and release threshold per electrode
        bytes((0x2B, 0x01, 0x01, 0x0E, 0x00, 0x01, 0x05, 0x01, 0x00, 0x00, 0x00, 0x00)),   # baseline filters
        bytes((0x5B, 0x00, 0x10, 0x20)),                       # debounce, 16 uA, 0.5 us / 1 ms period
        bytes((0x5E, 0x8F)),                                   # ECR: run all 12, baseline from the first reading
    )

    def __init__(self, addr, log):
        Addon.__init__(self, addr, log)
        self._touched = []

    def touched(self):
        """Which electrodes (0-11) have a finger on them now. Empty if none, or before the first reading."""
        self.wanted = True
        return list(self._touched)

    def read(self, bus, now):
        self._touched = touched_from(bus.write_read(self.addr, b"\x00", 2))

    def forget(self):
        self._touched = []


def touched_from(status):
    """MPR121 touch status registers 0x00 (ELE0-7) and 0x01 (ELE8-11 in bits 0-3) -> electrode numbers."""
    bits = (status[0] | (status[1] << 8)) & 0x0FFF
    return [n for n in range(12) if bits & (1 << n)]


class Distance(Addon):
    """VL53L0X continuous readings. Hardware initializes and calibrates it before polling begins."""
    NAME = "distance"
    INTERVAL = 40
    DATA_TIMEOUT_MS = 1000

    def __init__(self, addr, log):
        Addon.__init__(self, addr, log)
        self._mm = None
        self._last_ready = None

    def mm(self):
        """Distance in millimetres, or None when no recent reading is available."""
        self.wanted = True
        return self._mm

    def read(self, bus, now):
        if self._last_ready is None:
            self._last_ready = now
        if not bus.write_read(self.addr, b"\x13", 1)[0] & 0x07:
            if now - self._last_ready >= self.DATA_TIMEOUT_MS:
                raise OSError("no fresh range; press Run to initialize the sensor again")
            return False
        mm = mm_from(bus.write_read(self.addr, b"\x1E", 2))
        bus.write(self.addr, b"\x0B\x01")
        self._mm = mm
        self._last_ready = now

    def forget(self):
        self._mm = None
        self._last_ready = None


def mm_from(raw):
    """VL53L0X range result, big-endian mm. 8190 and above (and 0) mean nothing was seen."""
    mm = (raw[0] << 8) | raw[1]
    return mm if 0 < mm < 8190 else None


class Weather(Addon):
    """BME280 temperature and humidity. temp_c() -> degrees C, humidity() -> percent. Read once a second.
    A BMP280 (no humidity part) at the same address gives a temperature and humidity() None."""
    NAME = "weather"
    INTERVAL = 1000
    SETUP = (None,                   # identify the part before any writes
             bytes((0xF2, 0x01)),     # ctrl_hum: humidity x1 (must be written before ctrl_meas)
             bytes((0xF5, 0xA0)),     # config: 1 s between measurements, no filter
             bytes((0xF4, 0x27)))     # ctrl_meas: temperature x1, pressure x1, normal mode

    def __init__(self, addr, log):
        Addon.__init__(self, addr, log)
        self._has_humidity = False
        self._cal = None
        self._temp = self._hum = None

    def temp_c(self):
        """Temperature in degrees C, or None before the first reading."""
        self.wanted = True
        return self._temp

    def humidity(self):
        """Relative humidity in percent (0-100), or None."""
        self.wanted = True
        return self._hum

    def _configure(self, bus):
        if self._setup == 0:
            chip = bus.write_read(self.addr, b"\xD0", 1)[0]
            if chip not in (0x56, 0x57, 0x58, 0x60):
                raise OSError("expected a BME280 or BMP280")
            self._has_humidity = chip == 0x60
        elif self._setup != 1 or self._has_humidity:
            Addon._configure(self, bus)

    def read(self, bus, now):
        if self._cal is None:
            a = bus.write_read(self.addr, b"\x88", 26)
            b = bus.write_read(self.addr, b"\xE1", 7) if self._has_humidity else None
            self._cal = bme280_calibration(a, b)
            self._next = 0                     # the first measurement at the next tick, not a second from now
            return False
        self._temp, self._hum = bme280_values(self._cal, bus.write_read(self.addr, b"\xF7", 8 if self._has_humidity else 6))

    def forget(self):
        self._cal = None                       # read it again after setup: it may be a different board now
        self._temp = self._hum = None


def bme280_calibration(a, b):
    """The trimming values: 0x88-0xA1 (a, 26 bytes) and 0xE1-0xE7 (b, 7 bytes). Datasheet section 4.2.2."""
    t1 = a[0] | (a[1] << 8)
    t2, t3 = _s16(a[2], a[3]), _s16(a[4], a[5])
    if b is None:
        return t1, t2, t3
    h1 = a[25]
    h2, h3 = _s16(b[0], b[1]), b[2]
    h4 = (_s8(b[3]) << 4) | (b[4] & 0x0F)
    h5 = (_s8(b[5]) << 4) | (b[4] >> 4)
    h6 = _s8(b[6])
    return (t1, t2, t3, h1, h2, h3, h4, h5, h6)


def bme280_values(cal, d):
    """8 bytes from 0xF7 (pressure, temperature, humidity) -> (degrees C, percent). The datasheet's 32-bit integer
    formulas (section 4.2.3). A part that is switched off reads 0x80000 / 0x8000: that gives None."""
    t1, t2, t3 = cal[:3]
    adc_t = (d[3] << 12) | (d[4] << 4) | (d[5] >> 4)
    if adc_t == 0x80000:
        return None, None
    var1 = (((adc_t >> 3) - (t1 << 1)) * t2) >> 11
    var2 = (((((adc_t >> 4) - t1) * ((adc_t >> 4) - t1)) >> 12) * t3) >> 14
    t_fine = var1 + var2
    temp = ((t_fine * 5 + 128) >> 8) / 100
    if len(cal) == 3:
        return temp, None
    h1, h2, h3, h4, h5, h6 = cal[3:]
    adc_h = (d[6] << 8) | d[7]
    if adc_h == 0x8000:
        return temp, None
    v = t_fine - 76800
    v = ((((adc_h << 14) - (h4 << 20) - (h5 * v)) + 16384) >> 15) * \
        (((((((v * h6) >> 10) * (((v * h3) >> 11) + 32768)) >> 10) + 2097152) * h2 + 8192) >> 14)
    v = v - (((((v >> 15) * (v >> 15)) >> 7) * h1) >> 4)
    v = max(0, min(419430400, v))
    return temp, (v >> 12) / 1024


GAMEPAD_BUTTONS = (("select", 0), ("b", 1), ("y", 2), ("a", 5), ("x", 6), ("start", 16))   # seesaw pin numbers
_GAMEPAD_MASK = 0
for _name, _pin in GAMEPAD_BUTTONS:
    _GAMEPAD_MASK |= 1 << _pin
_MASK_BYTES = bytes(((_GAMEPAD_MASK >> 24) & 0xFF, (_GAMEPAD_MASK >> 16) & 0xFF, (_GAMEPAD_MASK >> 8) & 0xFF,
                     _GAMEPAD_MASK & 0xFF))
_GPIO_BULK = b"\x01\x04"            # seesaw GPIO base, BULK read: 4 bytes, one bit per pin
_STICK_X = b"\x09\x15"              # seesaw ADC base, channel offset 0x07 + pin 14
_STICK_Y = b"\x09\x16"              # pin 15


class Gamepad(Addon):
    """Adafruit's seesaw mini gamepad (ATtiny816 at 0x50). buttons() -> names held, stick() -> (x, y).
    The seesaw needs a moment between a request and its answer, so each tick reads the answer to the last request
    and sends the next one: buttons every 40 ms, each stick axis every 80 ms. Which way the stick counts as
    positive is from Adafruit's example and has not been checked on a real board."""
    NAME = "gamepad"
    RESET_MS = 500
    SETUP = (bytes((0x00, 0x7F, 0xFF)),                # software reset
             b"\x01\x03" + _MASK_BYTES,                # the button pins are inputs
             b"\x01\x0B" + _MASK_BYTES,                # with pull resistors on
             b"\x01\x05" + _MASK_BYTES)                # pulled up: a pressed button reads 0
    ASK = (_GPIO_BULK, _STICK_X, _GPIO_BULK, _STICK_Y)

    def __init__(self, addr, log):
        Addon.__init__(self, addr, log)
        self.forget()

    def buttons(self):
        """Names of the buttons held now: "a", "b", "x", "y", "select", "start". Empty before the first reading."""
        self.wanted = True
        return list(self._buttons)

    def stick(self):
        """(x, y), each -1.0 to 1.0, 0.0 in the middle (and before the first reading)."""
        self.wanted = True
        return self._stick

    def read(self, bus, now):
        measured = self._waiting is not None
        if self._waiting is not None:
            got = bus.read(self.addr, 4 if self._waiting == _GPIO_BULK else 2)
            if self._waiting == _GPIO_BULK:
                self._buttons = buttons_from(got)
            elif self._waiting == _STICK_X:
                self._stick = (stick_from(got), self._stick[1])
            else:
                self._stick = (self._stick[0], stick_from(got))
        self._waiting = self.ASK[self._ask]
        self._ask = (self._ask + 1) % len(self.ASK)
        bus.write(self.addr, self._waiting)
        return measured

    def forget(self):
        self._buttons = []
        self._stick = (0.0, 0.0)
        self._ask = 0
        self._waiting = None


def buttons_from(raw):
    """seesaw GPIO bulk read (4 bytes, big-endian, bit n = pin n) -> names of the buttons held (they read 0)."""
    bits = (raw[0] << 24) | (raw[1] << 16) | (raw[2] << 8) | raw[3]
    return [name for name, pin in GAMEPAD_BUTTONS if not bits & (1 << pin)]


def stick_from(raw):
    """seesaw ADC read (2 bytes, big-endian, 0-1023) -> -1.0..1.0, flipped as in Adafruit's gamepad example."""
    v = (raw[0] << 8) | raw[1]
    return max(-1.0, min(1.0, (1023 - v) / 511.5 - 1.0))


class Heart(Addon):
    """MAX30102 pulse sensor. ir() -> the newest raw infrared reading (0-262143); bigger with a finger on it.
    Raw light only: no heart rate or oxygen maths. A team can find beats by watching it rise and fall."""
    NAME = "heart"
    DATA_TIMEOUT_MS = 1000
    RESET_TIMEOUT_MS = 100
    SETUP = (bytes((0x09, 0x40)),                    # reset
             bytes((0x08, 0x5F)),                    # FIFO: average 4 samples, roll over when full
             bytes((0x0A, 0x27)),                    # ADC range 4096 nA, 100 samples a second, 411 us pulses
             bytes((0x0C, 0x24, 0x24)),              # red and infrared LEDs about 7 mA
             bytes((0x04, 0x00, 0x00, 0x00)),        # empty the FIFO
             bytes((0x09, 0x03)))                    # SpO2 mode: red and infrared samples

    def __init__(self, addr, log):
        Addon.__init__(self, addr, log)
        self._ir = None
        self._last_ready = None

    def ir(self):
        """The newest infrared light reading, or None before the first one."""
        self.wanted = True
        return self._ir

    def read(self, bus, now):
        if self._last_ready is None:
            self._last_ready = now
        ptr = bus.write_read(self.addr, b"\x04", 3)       # write pointer, overflow count, read pointer
        newest = newest_slot(ptr)
        if newest is None:
            if now - self._last_ready >= self.DATA_TIMEOUT_MS:
                raise OSError("timed out waiting for a fresh pulse sample")
            return False
        bus.write(self.addr, bytes((0x06, newest)))      # move the read pointer to the newest sample: skip the rest
        self._ir = ir_from(bus.write_read(self.addr, b"\x07", 6))
        self._last_ready = now

    def _configure(self, bus):
        if self._setup == 1 and bus.write_read(self.addr, b"\x09", 1)[0] & 0x40:
            if self._next - self._reset_at >= self.RESET_TIMEOUT_MS:
                raise OSError("timed out waiting for pulse sensor reset")
            return False
        Addon._configure(self, bus)

    def forget(self):
        self._ir = None
        self._last_ready = None


def newest_slot(ptr):
    """MAX30102 FIFO pointers (write, overflow, read) -> the slot of the newest sample, or None if nothing is new."""
    wr, ovf, rd = ptr[0] & 0x1F, ptr[1], ptr[2] & 0x1F
    if wr == rd and not ovf:
        return None
    return (wr - 1) & 0x1F


def ir_from(sample):
    """One SpO2-mode FIFO sample: red (3 bytes) then infrared (3 bytes), 18 bits each."""
    return ((sample[3] << 16) | (sample[4] << 8) | sample[5]) & 0x3FFFF


# PN532 commands, without the 0xD4 in front: set it up, try once to find a card (so it does not wait for one),
# then ask for a type A card (most stickers, key fobs and bank cards) again and again.
PN532_SETUP = (b"\x14\x01\x14\x01",          # SAMConfiguration: normal mode
               b"\x12\x04",                  # SetParameters: turn off automatic RATS and its long ATS reply
               b"\x32\x05\xFF\x01\x00")     # RFConfiguration: one passive activation try
PN532_LIST = b"\x4A\x01\x00"                 # InListPassiveTarget: 1 card, 106 kbps type A


class Nfc(Addon):
    """PN532 NFC reader over I2C. tag() -> the id of the card held on it, as text like "04A2B3C4", or None.
    Reads type A cards only (MIFARE, NTAG stickers), the id only, not what is written on the card.
    Each tick sends a command or checks whether the reader has answered, so it never waits for a card."""
    NAME = "nfc"
    WAIT_MS = 1000             # no answer this long: send the command again

    def __init__(self, addr, log):
        Addon.__init__(self, addr, log)
        self.forget()

    def tag(self):
        """The id of the card on the reader, or None (no card, or no reading yet)."""
        self.wanted = True
        return self._tag

    def read(self, bus, now):
        cmd = PN532_SETUP[self._cmd] if self._cmd < len(PN532_SETUP) else PN532_LIST
        if self._phase == "send":
            bus.write(self.addr, pn532_frame(cmd))
            self._phase, self._sent = "ack", now
            return False
        got = bus.read(self.addr, 7 if self._phase == "ack" else 32)
        if got[0] != 0x01:                           # first byte: 1 = ready. Not yet: look again next tick
            if now - self._sent >= self.WAIT_MS:
                raise OSError("timed out waiting for a PN532 response")
            return False
        reply = pn532_reply(got[1:])
        if self._phase == "ack":
            if reply != b"":
                raise OSError("invalid PN532 acknowledgement")
            self._phase, self._sent = "reply", now
            return False
        if not reply or reply[0] != cmd[0] + 1:
            raise OSError("unexpected PN532 response")
        self._phase = "send"
        if self._cmd < len(PN532_SETUP):
            self._cmd += 1
            return False
        self._tag = tag_from(reply)                  # "no card" is a reading too: the reader answered

    def forget(self):
        self._tag = None
        self._cmd = 0
        self._phase = "send"
        self._sent = 0


def pn532_frame(cmd):
    """A normal PN532 information frame from the host: preamble, start code, length and its check, TFI 0xD4, the
    command and its data, the data check, postamble. PN532 user manual section 6.2.1."""
    body = b"\xD4" + cmd
    n = len(body)
    return bytes((0x00, 0x00, 0xFF, n, (-n) & 0xFF)) + body + bytes(((-sum(body)) & 0xFF, 0x00))


def pn532_reply(data):
    """A frame from the PN532 (after its ready byte) -> the reply after 0xD5 (command code + 1, then data),
    b"" for an ACK frame, or None if it does not add up."""
    for i in range(len(data) - 1):
        if data[i] == 0x00 and data[i + 1] == 0xFF:
            break
    else:
        return None
    if i + 3 >= len(data):
        return None
    n, check = data[i + 2], data[i + 3]
    if n == 0 and check == 0xFF:
        return b"" if i >= 1 and data[i - 1] == 0 and i + 4 < len(data) and data[i + 4] == 0 else None
    if n == 0 or (n + check) & 0xFF:
        return None
    body = data[i + 4:i + 4 + n]
    if len(body) < n or i + 4 + n >= len(data) or (sum(body) + data[i + 4 + n]) & 0xFF or body[0] != 0xD5:
        return None
    return bytes(body[1:])


def tag_from(reply):
    """InListPassiveTarget reply (0x4B, cards found, then card 1: number, SENS_RES x2, SEL_RES, id length, id)
    -> the id as upper-case hex text, or None."""
    if not reply or reply[0] != 0x4B or len(reply) < 7 or reply[1] == 0:
        return None
    n = reply[6]
    uid = reply[7:7 + n]
    if len(uid) != n or n not in (4, 7, 10):
        return None
    return "".join("%02X" % b for b in uid)


DRIVERS = {"touch": Touch, "distance": Distance, "weather": Weather, "gamepad": Gamepad, "heart": Heart, "nfc": Nfc}


def make(name, addr, log):
    """The driver for an add-on found at addr. An unknown name still gets a plain (truthy) Addon."""
    return DRIVERS.get(name, Addon)(addr, log)
