"""Check the parts that plug into a 313 Box: the I2C bus, the VL53L0X distance sensor, the PCM5102 DAC and the amp.

    python3 firmware/tools/check_parts.py                 # all checks, finds the box by its USB name
    python3 firmware/tools/check_parts.py i2c distance    # only these: i2c, distance, tone
    python3 firmware/tools/check_parts.py tone /dev/cu.usbmodem1201
    python3 firmware/tools/check_parts.py tone --seconds=60   # a long tone, to probe the DAC with a meter while it plays

i2c       lists every address on the bus. The OLED is 0x3C; a VL53L0X is 0x29.
distance  reads the VL53L0X's model ID (0xEE) with no driver, then 20 distances with adafruit_vl53l0x if the box
          has it: move a hand from far to near over the sensor while it runs.
tone      plays 440 Hz for 2 s, then a slow rise, out of the PCM5102 (I2S on GP20/21/22). Listen in headphones on
          the DAC module's jack or the box's jack, and on the speaker with nothing in the box's jack.

Where each part plugs in: docs/hardware/313box-back-sockets.png. It stops the box's program and restarts it at the
end, like box_check.py. Needs pyserial.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import box_check as B  # noqa: E402

SETUP = r'''
import time, board, busio, displayio
displayio.release_displays()      # the box's screen holds the I2C pins until it is let go
def say(*a):
    print("RESULT", *a)
'''

I2C = r'''
i2c = busio.I2C(board.GP3, board.GP2, frequency=400000)
while not i2c.try_lock():
    pass
found = i2c.scan()
i2c.unlock()
say("i2c | found", " ".join("0x%02X" % a for a in found) or "nothing")
say("i2c | OLED 0x3C", "PASS" if 0x3C in found else "FAIL")
say("i2c | VL53L0X 0x29", "PASS" if 0x29 in found else "FAIL")
i2c.deinit()
'''

DISTANCE = r'''
i2c = busio.I2C(board.GP3, board.GP2, frequency=400000)
while not i2c.try_lock():
    pass
buf = bytearray(1)
try:
    i2c.writeto_then_readfrom(0x29, bytes([0xC0]), buf)
    say("distance | model ID 0x%02X" % buf[0], "PASS" if buf[0] == 0xEE else "FAIL")
except OSError as e:
    say("distance | model ID", "FAIL", e)
i2c.unlock()
try:
    import adafruit_vl53l0x
    s = adafruit_vl53l0x.VL53L0X(i2c)
    s.measurement_timing_budget = 20000
    say("distance | reading for 4 s: move a hand from far to near")
    got = []
    for i in range(20):
        got.append(s.range)
        time.sleep(0.2)
    say("distance | mm", " ".join(str(v) for v in got))
    near = [v for v in got if v < 8000]
    say("distance | readings in range", "PASS" if near else "FAIL", "%d of 20" % len(near))
except ImportError:
    say("distance | readings", "SKIP", "adafruit_vl53l0x is not in /lib on the box")
except Exception as e:
    say("distance | readings", "FAIL", repr(e))
i2c.deinit()
'''

TONE = r'''
import array, math, audiobusio, audiocore
RATE = 22050
def sine(hz, vol=0.4):
    n = int(RATE / hz)                # one cycle, looped
    return audiocore.RawSample(array.array("h", [int(vol * 32767 * math.sin(2 * math.pi * i / n)) for i in range(n)]),
                               sample_rate=RATE)
try:
    out = audiobusio.I2SOut(bit_clock=board.GP20, word_select=board.GP21, data=board.GP22)
except Exception as e:
    say("tone | I2S out", "FAIL", repr(e))
else:
    say("tone | I2S out", "PASS", "playing 440 Hz for __SECONDS__ s, listen now")
    out.play(sine(440), loop=True)
    time.sleep(__SECONDS__)
    out.stop()
    for hz in (220, 330, 440, 660, 880):
        out.play(sine(hz), loop=True)
        time.sleep(0.4)
        out.stop()
    say("tone | done", "did you hear it? (on the jack, then on the speaker with the jack empty)")
    out.deinit()
'''

PARTS = {"i2c": I2C, "distance": DISTANCE, "tone": TONE}


def main():
    args = sys.argv[1:]
    seconds = next((int(a[10:]) for a in args if a.startswith("--seconds=")), 2)
    port = next((a for a in args if a.startswith("/dev/")), None) or B.find_port()
    picked = [a for a in args if a in PARTS] or list(PARTS)
    if not port:
        print("No 313 Box found. Plug it in, or name the port.")
        return 1
    box = B.open_port(port)
    try:
        if not B.raw_repl(box):
            print("The box did not answer.")
            return 1
        code = (SETUP + "".join(PARTS[p] for p in picked) + 'print("DONE 0")\n').replace("__SECONDS__", str(seconds))
        out = B.run_on_box(box, code, 60 + seconds,on_line=lambda s: print(s[7:]) if s.startswith("RESULT ") else None)
    finally:
        B.restart(box)
        box.close()
    for line in out.splitlines():
        if "Error" in line or "Traceback" in line:
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
