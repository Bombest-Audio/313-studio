"""The add-on drivers (lib/box/addonread.py) against made-up register bytes laid out as in each datasheet.
None of this has met a real sensor yet. Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from boxcase import BoxCase  # noqa: E402
import box  # noqa: E402
from box import addonread as A  # noqa: E402
from box import hooks  # noqa: E402


class FakeBus:
    """Records writes. write_read answers from regs (first byte written = the register); read pops from reads."""

    def __init__(self, regs=None, reads=None):
        self.regs = regs or {}
        self.reads = list(reads or [])
        self.writes = []
        self.broken = None

    def _check(self):
        if self.broken:
            raise self.broken

    def write(self, addr, data):
        self._check()
        self.writes.append(bytes(data))

    def write_read(self, addr, data, n):
        self._check()
        return bytearray(self.regs[data[0]][:n])

    def read(self, addr, n):
        self._check()
        return bytearray(self.reads.pop(0)[:n])


def run_setup(addon, bus, now=0):
    """Ask for a reading, then tick through the setup writes. Returns the time after them."""
    for index, _ in enumerate(addon.SETUP):
        addon.tick(now, bus)
        now += max(20, addon.RESET_MS) if index == 0 else 20
    return now


class Quiet:
    def __init__(self):
        self.lines = []

    def __call__(self, message):
        self.lines.append(message)


class TouchTests(unittest.TestCase):
    def test_status_bits_are_electrode_numbers(self):
        self.assertEqual(A.touched_from(bytes((0x05, 0x08))), [0, 2, 11])
        self.assertEqual(A.touched_from(bytes((0x00, 0x90))), [])        # over-current and proximity bits ignored

    def test_nothing_happens_until_a_team_asks(self):
        touch, bus = A.Touch(0x5A, Quiet()), FakeBus()
        touch.tick(0, bus)
        self.assertEqual(bus.writes, [])

    def test_sets_up_then_reads_the_status_registers(self):
        touch, bus = A.Touch(0x5A, Quiet()), FakeBus({0x00: bytes((0x02, 0x01))})
        self.assertEqual(touch.touched(), [])
        now = run_setup(touch, bus)
        self.assertEqual(bus.writes[0], bytes((0x80, 0x63)))
        self.assertEqual(bus.writes[-1], bytes((0x5E, 0x8F)))           # last: run all 12 electrodes
        self.assertEqual(len(bus.writes[2]), 25)                         # register + touch/release for 12
        touch.tick(now, bus)
        self.assertEqual(touch.touched(), [1, 8])


class DistanceTests(unittest.TestCase):
    def test_range_bytes(self):
        self.assertEqual(A.mm_from(bytes((0x01, 0x2C))), 300)
        self.assertIsNone(A.mm_from(bytes((0x1F, 0xFE))))              # 8190: nothing in range
        self.assertIsNone(A.mm_from(bytes((0x00, 0x00))))

    def test_reads_then_clears_the_interrupt(self):
        dist, bus = A.Distance(0x29, Quiet()), FakeBus({0x13: b"\x04", 0x1E: bytes((0x00, 0x96))})
        dist.mm()
        now = run_setup(dist, bus)
        dist.tick(now, bus)
        self.assertEqual(dist.mm(), 150)
        self.assertEqual(bus.writes[-1], b"\x0B\x01")
        bus.regs[0x1E] = bytes((0x00, 0xC8))
        dist.tick(now + 10, bus)                                         # too soon: still the last reading
        self.assertEqual(dist.mm(), 150)
        dist.tick(now + 40, bus)
        self.assertEqual(dist.mm(), 200)

    def test_clears_the_last_value_when_measurements_stop(self):
        dist = A.Distance(0x29, Quiet())
        bus = FakeBus({0x13: b"\x04", 0x1E: b"\x00\x96"})
        dist.mm()
        dist.tick(0, bus)
        bus.regs[0x13] = b"\x00"
        dist.tick(40, bus)
        self.assertEqual(dist.mm(), 150)
        self.assertEqual(bus.writes, [b"\x0B\x01"])
        dist.tick(1000, bus)
        self.assertIsNone(dist.mm())


def bme280_bytes(t1, t2, t3, h1, h2, h3, h4, h5, h6):
    """Calibration registers 0x88-0xA1 and 0xE1-0xE7 as the chip stores them."""
    a = bytearray(26)
    a[0:2] = t1.to_bytes(2, "little")
    a[2:4] = t2.to_bytes(2, "little", signed=True)
    a[4:6] = t3.to_bytes(2, "little", signed=True)
    a[25] = h1
    b = bytearray(7)
    b[0:2] = h2.to_bytes(2, "little", signed=True)
    b[2] = h3
    b[3] = (h4 >> 4) & 0xFF
    b[4] = (h4 & 0x0F) | ((h5 & 0x0F) << 4)
    b[5] = (h5 >> 4) & 0xFF
    b[6] = h6 & 0xFF
    return bytes(a), bytes(b)


def bme280_data(adc_t, adc_h):
    return bytes((0, 0, 0, (adc_t >> 12) & 0xFF, (adc_t >> 4) & 0xFF, (adc_t & 0x0F) << 4, adc_h >> 8, adc_h & 0xFF))


def humidity_double(cal, adc_t, adc_h):
    """The datasheet's floating-point formulas (section 8.1), as a second opinion on the integer ones."""
    t1, t2, t3, h1, h2, h3, h4, h5, h6 = cal
    v1 = (adc_t / 16384.0 - t1 / 1024.0) * t2
    v2 = ((adc_t / 131072.0 - t1 / 8192.0) ** 2) * t3
    h = (v1 + v2) - 76800.0
    h = (adc_h - (h4 * 64.0 + h5 / 16384.0 * h)) * (h2 / 65536.0 * (1.0 + h6 / 67108864.0 * h * (1.0 + h3 / 67108864.0 * h)))
    h = h * (1.0 - h1 * h / 524288.0)
    return max(0.0, min(100.0, h))


class WeatherTests(unittest.TestCase):
    CAL = (27504, 26435, -1000, 75, 362, 0, 313, 50, 30)     # T1-T3 from the datasheet's worked example

    def test_calibration_round_trip(self):
        self.assertEqual(A.bme280_calibration(*bme280_bytes(*self.CAL)), self.CAL)

    def test_negative_h4_and_h5(self):
        cal = (27504, 26435, -1000, 75, 362, 0, -20, -7, -3)
        self.assertEqual(A.bme280_calibration(*bme280_bytes(*cal)), cal)

    def test_datasheet_temperature_example(self):
        temp, _ = A.bme280_values(self.CAL, bme280_data(519888, 30000))
        self.assertEqual(temp, 25.08)                      # BMP280/BME280 datasheet: adc_T 519888 -> 25.08 C

    def test_humidity_agrees_with_the_floating_point_formula(self):
        for adc_h in (20000, 27000, 32000, 38000):
            with self.subTest(adc_h=adc_h):
                _, hum = A.bme280_values(self.CAL, bme280_data(519888, adc_h))
                self.assertAlmostEqual(hum, humidity_double(self.CAL, 519888, adc_h), delta=0.05)
                self.assertTrue(0 <= hum <= 100)

    def test_parts_that_are_switched_off(self):
        self.assertEqual(A.bme280_values(self.CAL, bme280_data(0x80000, 30000)), (None, None))
        temp, hum = A.bme280_values(self.CAL, bme280_data(519888, 0x8000))      # humidity disabled
        self.assertEqual((temp, hum), (25.08, None))

    def test_driver_reads_calibration_then_a_measurement(self):
        a, b = bme280_bytes(*self.CAL)
        weather = A.Weather(0x77, Quiet())
        bus = FakeBus({0xD0: b"\x60", 0x88: a, 0xE1: b, 0xF7: bme280_data(519888, 30000)})
        self.assertIsNone(weather.temp_c())
        now = run_setup(weather, bus)
        self.assertEqual(bus.writes[0], b"\xF2\x01")          # humidity setting before ctrl_meas
        weather.tick(now, bus)                                 # calibration
        self.assertIsNone(weather.temp_c())
        weather.tick(now + 20, bus)                            # the next tick, not a second later
        self.assertEqual(weather.temp_c(), 25.08)
        self.assertIsNotNone(weather.humidity())


    def test_bmp280_never_uses_humidity_registers(self):
        a, _ = bme280_bytes(*self.CAL)
        weather = A.Weather(0x77, Quiet())
        bus = FakeBus({0xD0: b"\x58", 0x88: a, 0xF7: bme280_data(519888, 30000)[:6]})
        weather.temp_c()
        now = run_setup(weather, bus)
        weather.tick(now, bus)
        weather.tick(now + 20, bus)
        self.assertEqual(weather.temp_c(), 25.08)
        self.assertIsNone(weather.humidity())
        self.assertEqual([write[0] for write in bus.writes], [0xF5, 0xF4])

    def test_an_unrecognized_chip_is_not_configured(self):
        log = Quiet()
        weather = A.Weather(0x77, log)
        bus = FakeBus({0xD0: b"\x00"})
        weather.temp_c()
        run_setup(weather, bus)
        self.assertEqual(bus.writes, [])
        self.assertIsNone(weather.temp_c())
        self.assertEqual(len(log.lines), 1)


class GamepadTests(unittest.TestCase):
    def test_buttons_read_zero_when_held(self):
        self.assertEqual(A.buttons_from(b"\xFF\xFF\xFF\xFF"), [])
        held = 0xFFFFFFFF & ~((1 << 5) | (1 << 16))
        self.assertEqual(A.buttons_from(held.to_bytes(4, "big")), ["a", "start"])

    def test_stick(self):
        self.assertAlmostEqual(A.stick_from((512).to_bytes(2, "big")), 0.0, delta=0.01)
        self.assertEqual(A.stick_from((0).to_bytes(2, "big")), 1.0)
        self.assertEqual(A.stick_from((1023).to_bytes(2, "big")), -1.0)

    def test_waits_for_reset_before_configuring_pins(self):
        pad, bus = A.Gamepad(0x50, Quiet()), FakeBus()
        pad.buttons()
        for now in (0, 20, 480):
            pad.tick(now, bus)
        self.assertEqual(bus.writes, [b"\x00\x7F\xFF"])
        pad.tick(500, bus)
        self.assertEqual(len(bus.writes), 2)

    def test_each_tick_reads_the_last_answer_and_asks_the_next(self):
        held = (0xFFFFFFFF & ~(1 << 1)).to_bytes(4, "big")
        pad = A.Gamepad(0x50, Quiet())
        bus = FakeBus(reads=[held, (0).to_bytes(2, "big")])
        self.assertEqual(pad.stick(), (0.0, 0.0))
        now = run_setup(pad, bus)
        pad.tick(now, bus)
        self.assertEqual(bus.writes[-1], b"\x01\x04")          # asks for the buttons
        pad.tick(now + 20, bus)
        self.assertEqual(pad.buttons(), ["b"])
        self.assertEqual(bus.writes[-1], b"\x09\x15")          # then the stick's x
        pad.tick(now + 40, bus)
        self.assertEqual(pad.stick(), (1.0, 0.0))


class HeartTests(unittest.TestCase):
    def test_newest_slot(self):
        self.assertIsNone(A.newest_slot((5, 0, 5)))            # nothing new
        self.assertEqual(A.newest_slot((5, 0, 2)), 4)
        self.assertEqual(A.newest_slot((5, 3, 5)), 4)          # full: the pointers meet
        self.assertEqual(A.newest_slot((0, 0, 30)), 31)        # wrapped round

    def test_ir_is_the_second_18_bit_value(self):
        self.assertEqual(A.ir_from(bytes((0x01, 0x00, 0x00, 0xFF, 0x12, 0x34))), 0x31234)

    def test_jumps_to_the_newest_sample(self):
        heart = A.Heart(0x57, Quiet())
        bus = FakeBus({0x09: b"\x00", 0x04: bytes((3, 0, 0)), 0x07: bytes((0, 0, 0, 0x00, 0xC3, 0x50))})
        heart.ir()
        now = run_setup(heart, bus)
        heart.tick(now, bus)
        self.assertEqual(bus.writes[-1], bytes((0x06, 2)))
        self.assertEqual(heart.ir(), 50000)

    def test_reset_must_finish_before_the_next_write(self):
        heart, bus = A.Heart(0x57, Quiet()), FakeBus({0x09: b"\x40"})
        heart.ir()
        heart.tick(0, bus)
        heart.tick(20, bus)
        self.assertEqual(bus.writes, [b"\x09\x40"])
        bus.regs[0x09] = b"\x00"
        heart.tick(40, bus)
        self.assertEqual(bus.writes[-1], b"\x08\x5F")

    def test_reset_timeout_uses_normal_retry(self):
        log = Quiet()
        heart, bus = A.Heart(0x57, log), FakeBus({0x09: b"\x40"})
        heart.ir()
        for now in range(0, 200, 20):
            heart.tick(now, bus)
        self.assertEqual(len(log.lines), 1)
        self.assertEqual(bus.writes, [b"\x09\x40"])

    def test_stale_ir_times_out(self):
        log = Quiet()
        heart = A.Heart(0x57, log)
        bus = FakeBus({0x09: b"\x00", 0x04: b"\x01\x00\x00", 0x07: b"\x00\x00\x00\x00\xC3\x50"})
        heart.ir()
        now = run_setup(heart, bus)
        heart.tick(now, bus)
        self.assertEqual(heart.ir(), 50000)
        bus.regs[0x04] = b"\x01\x00\x01"
        for t in range(now + 20, now + 1100, 20):
            heart.tick(t, bus)
        self.assertIsNone(heart.ir())
        self.assertEqual(len(log.lines), 1)


def pn532_reply_frame(body):
    """A frame as the PN532 sends it, with the ready byte first."""
    n = len(body)
    return bytes((0x01, 0x00, 0x00, 0xFF, n, (-n) & 0xFF)) + body + bytes(((-sum(body)) & 0xFF, 0x00))


ACK = bytes((0x01, 0x00, 0x00, 0xFF, 0x00, 0xFF, 0x00))
NOT_READY = bytes(7)


class NfcTests(unittest.TestCase):
    def test_frames_match_the_user_manual(self):
        self.assertEqual(A.pn532_frame(b"\x4A\x01\x00"), bytes.fromhex("0000FF04FCD44A0100E100"))
        self.assertEqual(A.pn532_frame(b"\x14\x01\x14\x01"), bytes.fromhex("0000FF05FBD41401140102" + "00"))

    def test_reply_parsing(self):
        self.assertEqual(A.pn532_reply(ACK[1:]), b"")
        self.assertIsNone(A.pn532_reply(ACK[1:-1]))
        self.assertIsNone(A.pn532_reply(b"\x00\x00\xFF\x00\xFF\x01"))
        card = bytes.fromhex("D54B010100040804DEADBEEF")
        self.assertEqual(A.pn532_reply(pn532_reply_frame(card)[1:]), card[1:])
        bad = bytearray(pn532_reply_frame(card))
        bad[-2] ^= 1                                           # wrong data check
        self.assertIsNone(A.pn532_reply(bytes(bad[1:])))
        self.assertIsNone(A.pn532_reply(bytes(6)))

    def test_tag_id(self):
        self.assertEqual(A.tag_from(bytes.fromhex("4B010100040804DEADBEEF")), "DEADBEEF")
        self.assertIsNone(A.tag_from(bytes.fromhex("4B00")))   # no card
        self.assertIsNone(A.tag_from(None))

    def test_sets_up_then_finds_a_card_without_waiting(self):
        nfc = A.Nfc(0x24, Quiet())
        bus = FakeBus(reads=[NOT_READY, ACK, pn532_reply_frame(b"\xD5\x15"),          # SAMConfiguration
                             ACK, pn532_reply_frame(b"\xD5\x13"),                     # SetParameters
                             ACK, pn532_reply_frame(b"\xD5\x33"),                     # RFConfiguration
                             ACK, pn532_reply_frame(bytes.fromhex("D54B0101004400070488AABBCCDDEE"))])
        self.assertIsNone(nfc.tag())
        now = 0
        for _ in range(14):
            nfc.tick(now, bus)
            now += 20
        self.assertEqual(nfc.tag(), "0488AABBCCDDEE")
        self.assertEqual(bus.writes[0][5:7], b"\xD4\x14")
        self.assertEqual([w[5:7] for w in bus.writes[:4]], [b"\xD4\x14", b"\xD4\x12", b"\xD4\x32", b"\xD4\x4A"])
        self.assertEqual(A.PN532_SETUP[1], b"\x12\x04")
        self.assertEqual(A.PN532_SETUP[2], b"\x32\x05\xFF\x01\x00")

    def test_sends_again_if_the_reader_never_answers(self):
        nfc = A.Nfc(0x24, Quiet())
        bus = FakeBus(reads=[NOT_READY] * 100)
        nfc.tag()
        for now in range(0, 1200, 20):
            nfc.tick(now, bus)
        self.assertEqual(len(bus.writes), 1)
        nfc.tick(2000, bus)
        self.assertEqual(len(bus.writes), 2)

    def test_setup_rejects_an_unrelated_response(self):
        nfc = A.Nfc(0x24, Quiet())
        bus = FakeBus(reads=[ACK, pn532_reply_frame(b"\xD5\x33")])
        nfc.tag()
        for now in (0, 20, 40, 1040):
            nfc.tick(now, bus)
        self.assertEqual(bus.writes, [A.pn532_frame(A.PN532_SETUP[0])] * 2)


class FaultTests(unittest.TestCase):
    def test_empty_distance_retries_log_once_until_a_measurement(self):
        log = Quiet()
        dist, bus = A.Distance(0x29, log), FakeBus({0x13: b"\x00"})
        dist.mm()
        for now in range(0, 6500, 40):
            dist.tick(now, bus)
        self.assertEqual(len(log.lines), 1)
        bus.regs.update({0x13: b"\x04", 0x1E: b"\x00\x96"})
        for now in range(6500, 8000, 40):
            dist.tick(now, bus)
        self.assertEqual(dist.mm(), 150)
        bus.broken = OSError(19)
        dist.tick(8040, bus)
        self.assertEqual(len(log.lines), 2)

    def test_a_reader_with_no_card_on_it_has_answered(self):
        log = Quiet()
        nfc = A.Nfc(0x24, log)
        nfc.tag()
        setup = [f for body in (b"\xD5\x15", b"\xD5\x13", b"\xD5\x33") for f in (ACK, pn532_reply_frame(body))]
        bus = FakeBus(reads=[NOT_READY] * 60 + setup + [ACK, pn532_reply_frame(b"\xD5\x4B\x00")] + [NOT_READY] * 60)
        for now in range(0, 6000, 20):
            nfc.tick(now, bus)
            if not bus.reads:
                break
        self.assertEqual(len(log.lines), 2)             # one line for each time it went quiet

    def test_unready_nfc_retries_log_once(self):
        log = Quiet()
        nfc = A.Nfc(0x24, log)
        nfc.tag()
        bus = FakeBus(reads=[NOT_READY] * 500)
        for now in range(0, 6500, 20):
            nfc.tick(now, bus)
        self.assertEqual(len(log.lines), 1)

    def test_a_sensor_that_stops_answering(self):
        log = Quiet()
        dist, bus = A.Distance(0x29, log), FakeBus({0x13: b"\x04", 0x1E: bytes((0x00, 0x96))})
        dist.mm()
        now = run_setup(dist, bus)
        dist.tick(now, bus)
        self.assertEqual(dist.mm(), 150)
        bus.broken = OSError(19)
        dist.tick(now + 40, bus)                               # never raises
        dist.tick(now + 2000, bus)
        self.assertIsNone(dist.mm())
        self.assertEqual(len(log.lines), 1)                    # said once
        bus.broken = None
        bus.writes = []
        dist.tick(now + 3100, bus)
        self.assertEqual(bus.writes, [b"\x0B\x01"])           # new measurement after a transient fault

    def test_a_driver_bug_never_reaches_the_engine(self):
        touch, bus = A.Touch(0x5A, Quiet()), FakeBus({0x00: b""})     # too few bytes: IndexError inside
        touch.touched()
        touch.tick(run_setup(touch, bus), bus)
        self.assertEqual(touch.touched(), [])

    def test_every_add_on_name_has_a_driver(self):
        self.assertEqual(sorted(A.DRIVERS), ["distance", "gamepad", "heart", "nfc", "touch", "weather"])
        self.assertTrue(A.make("someday", 0x10, Quiet()))      # unknown chips are still "plugged in"


class TeamCodeTests(BoxCase):
    MY_BOX = (
        "import box\n"
        "seen = []\n"
        "@box.every(0.05)\n"
        "def look():\n"
        "    if 'distance' in box.addons and box.addons['distance']:\n"
        "        seen.append(box.addons['distance'].mm())\n"
    )

    def test_a_plugged_in_add_on_reads_none_before_its_first_reading(self):
        self.hw.plug_in("distance")
        self.box.run(0.2)
        self.assertTrue(box.addons["distance"])
        self.assertIsNone(box.addons["distance"].mm())
        self.assertEqual(hooks.errors, [])


if __name__ == "__main__":
    unittest.main()
