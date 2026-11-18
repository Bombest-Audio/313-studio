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
