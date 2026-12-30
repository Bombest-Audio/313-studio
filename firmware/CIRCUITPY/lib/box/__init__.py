# The box API. A team's my_box.py does `import box` and uses what's here; code.py calls box.run().
# Student-facing reference: docs/box-api.md (also the cheat sheet in every AI prompt pack).
from . import hooks
from .hooks import on_pad, on_release, on_key, on_swipe, on_shake, on_tap, on_start, on_step, every
from .sequencer import Beat
from .api import Sounds, Pads, Knobs, Motion, Hand, Screen, Midi, Addons, Effects, Music
from .notes import hz as _hz

VERSION = "0.7.12"

beat = Beat()
sounds = Sounds()
pads = Pads()
knobs = Knobs()
motion = Motion()
hand = Hand()
screen = Screen()
midi = Midi()
addons = Addons()
effects = Effects()
music = Music()
hooks.typo_check = effects.typo


def note(name):
    """A note name -> Hz: box.note("A4") is 440.0, box.note("C3") is 130.81."""
    return _hz(name)


def run():
    """Start the 313 engine. Never returns."""
    from .engine import Engine
    Engine().run()
