# Is the box running from USB or from its batteries? Pure Python.
# On batteries the engine keeps the volume down (pins.BATTERY_VOLUME_CAP) so the amp can't pull the cells flat.


def on_usb(sense, talking):
    """sense: what the USB power pin reads (True, False, or None when the board has no such pin).
    talking: is a computer connected over USB right now (supervisor.runtime.usb_connected).
    The pin alone is not enough: on the first RP2350-Plus board it read False while a laptop powered the box,
    so the volume was halved all the time. A computer that is talking to the box is also powering it."""
    if sense is None:
        return True
    return bool(sense) or bool(talking)


class VolumeLimit:
    """The volume someone asked for, and the level that may go to the amp right now.
    The power source can change while the box is on (a computer is plugged in after the boot, or pulled out), so
    the asked volume is kept and the level is worked out again whenever the source changes."""

    def __init__(self, cap):
        self.cap = cap            # the share of the asked volume allowed on batteries (pins.BATTERY_VOLUME_CAP)
        self.asked = 0.0
        self.usb = True

    def level(self):
        return self.asked * (1.0 if self.usb else self.cap)

    def ask(self, volume):
        """Someone set the volume (0..1). Returns the level to send to the amp."""
        self.asked = max(0.0, min(1.0, volume))
        return self.level()

    def power(self, usb):
        """The power source was read again. Returns the new level if it changed, else None (nothing to send)."""
        usb = bool(usb)
        if usb == self.usb:
            return None
        self.usb = usb
        return self.level()
