# Calibrate the chip's temperature sensor. Run it once per box, from the >>> prompt:
#     import calibrate_temp
#
# The sensor is a diode inside the chip. Its voltage drops about 1.7 mV for each degree C. The formula
# that turns volts into degrees uses typical numbers, and every chip is a bit different, so the reading
# can be far off. This finds how far off yours is (the "offset") by comparing it with a thermometer.
#
# What it can't fix:
#   - It measures the chip, not the room. The chip warms up when it works hard, so busy code reads higher.
#   - One offset is exact at the temperature you calibrated at. Far colder or hotter, it drifts again.
import time

import microcontroller

READS = 200


def average_temp():
    total = 0.0
    for _ in range(READS):
        total += microcontroller.cpu.temperature
        time.sleep(0.005)      # fine here: this is a one-off tool, not a main loop
    return total / READS


print()
print("Leave the box alone for a minute first, so the chip settles at room temperature.")
print("Reading the sensor", READS, "times...")
raw = average_temp()
print("chip says", round(raw, 1), "C")

answer = input("What does your thermometer say, in C? ")
room = float(answer)
offset = round(room - raw, 1)

print()
print("offset is", offset, "C")
print("Add this line to settings.toml on the CIRCUITPY drive:")
print()
print('CPU_TEMP_OFFSET = "%s"' % offset)
print()
print("Lesson 00 reads it and adds it to every temperature it prints.")
