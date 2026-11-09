# boot.py runs once at power-on, before code.py.
# Normal: hide the CIRCUITPY drive and let code (and 313 Studio over the serial REPL) write files.
# Recovery: hold MUTE while switching on -> the USB drive comes back (read-only to code), for mentors.
import board
import digitalio
import storage
import supervisor

RECOVERY_PIN = board.GP7          # MUTE key (see lib/box/pins.py FN_KEYS)

# The name Chrome shows in its device picker. Must run before USB starts, so it lives here.
try:
    supervisor.set_usb_identification(manufacturer="D-Hack", product="313 Box")
except (AttributeError, RuntimeError):
    pass

key = digitalio.DigitalInOut(RECOVERY_PIN)
key.switch_to_input(pull=digitalio.Pull.UP)
recovery = not key.value          # keys pull to GND when pressed
key.deinit()

if not recovery:
    storage.disable_usb_drive()
    storage.remount("/", readonly=False)
