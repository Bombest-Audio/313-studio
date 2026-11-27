# The box API. A team's my_box.py does `import box` and uses what's here; code.py calls box.run().
# Student-facing reference: docs/box-api.md (also the cheat sheet in every Gemini prompt pack).
from . import hooks
from .hooks import on_pad, on_release, on_key, on_swipe, on_shake, on_tap, on_start, every
from .sequencer import Beat
from .api import Sounds, Pads, Knobs, Motion, Hand, Screen, Midi, Addons, Effects

VERSION = "0.3.0"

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
hooks.typo_check = effects.typo


def run():
    """Start the 313 engine. Never returns."""
    from .engine import Engine
    Engine().run()
