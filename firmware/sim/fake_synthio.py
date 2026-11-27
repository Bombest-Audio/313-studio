# Stand-in for CircuitPython's synthio, so lib/box/sound.py can build notes on a computer.
# Every class just remembers what it was given, so tests can look at it.
import sys
import types


class Thing:
    def __init__(self, *args, **settings):
        self.args = args
        self.settings = settings


class Note(Thing):
    pass


class Envelope(Thing):
    pass


class LFO(Thing):
    pass


class Biquad(Thing):
    pass


class FilterMode:
    LOW_PASS = "low_pass"
    BAND_PASS = "band_pass"


class Synthesizer(Thing):
    """No low_pass_filter method: that is the CircuitPython 10 behaviour, so sound.py takes the Biquad route."""


def install():
    module = types.ModuleType("synthio")
    for cls in (Note, Envelope, LFO, Biquad, FilterMode, Synthesizer):
        setattr(module, cls.__name__, cls)
    sys.modules["synthio"] = module
