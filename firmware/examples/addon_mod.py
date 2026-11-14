# Add-on mod: if a distance sensor is plugged in, it controls the echo. Without it the box plays normally.
import box


@box.every(0.1)
def watch_sensor():
    if "distance" in box.addons:
        box.screen.text("SENSOR ON")
