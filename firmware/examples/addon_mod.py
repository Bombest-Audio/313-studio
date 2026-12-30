# Add-on mods: the box plays like the beat machine. When it finds an add-on sensor, it says which one
# and turns on an echo for every sound. Without an add-on it says NO ADD-ON and plays as normal.
# The box looks for add-ons when it starts. Plug one in, then press Run so the box looks again.
# Pad 16 (top right) shows the next add-on, if more than one is plugged in.
#
# This example uses the names of the sensors. See Add-ons in 313 Studio for how to read their values.
import box

ADDONS = ["touch", "distance", "weather", "nfc", "gamepad", "heart"]
found = []                                    # the add-ons the box found
shown = [0]                                   # which one the screen showed last


@box.on_start
def start():
    for name in ADDONS:
        if name in box.addons:
            found.append(name)
    if not found:
        box.screen.text("NO ADD-ON", 4)
        return
    box.screen.text(found[0].upper(), 4)
    for sound in box.sounds.names():
        box.sounds[sound].fx = 0.4                # a little of every sound goes into the echo


@box.on_pad
def next_addon(n):
    if n == 15 and found:
        shown[0] = (shown[0] + 1) % len(found)
        box.screen.text(found[shown[0]].upper(), 4)
