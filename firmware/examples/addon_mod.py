# Add-on mod: plug in a sensor and it changes the sound. Without add-ons the box plays normally.
# Distance: your hand height bends the bass. Touch pads: each one plays a sound.
# A sensor gives None (or an empty list) until it has measured once, so check before you use the number.
import box

touch_sounds = ["kick", "snare", "hat_closed", "clap"]
held = []


@box.every(0.1)
def watch_distance():
    if "distance" in box.addons:
        mm = box.addons["distance"].mm()
        if mm is None:
            return                          # nothing in range yet
        box.sounds["bass"].pitch = 40 + min(mm, 400) / 10     # 1 Hz higher per cm, up to 40 cm
        box.screen.number(mm // 10, "CM", 0.2)


@box.every(0.05)
def watch_touch():
    global held
    if "touch" not in box.addons:
        return
    now = box.addons["touch"].touched()
    for n in now:
        if n not in held and n < len(touch_sounds):
            box.sounds[touch_sounds[n]].play()
    held = now
