# A sound's effect send: how much of it goes into the echo, on top of the echo the FX knob puts on everything.
# Pure Python. The box does it with a second copy of the sound, quieter, played into an echo that lets only the
# repeats through (hw.py builds that path). This module only works out what the copy is.


def recipe(sound):
    """The recipe for the copy of this sound that goes to the echo, or None if it sends nothing.
    The copy is the same sound at `fx` times its volume (fx is 0 to 1, docs/project-format.md).
    A recorded clip has no copy: clips play through the mixer, not the synth."""
    amount = sound.get("fx") or 0
    if amount <= 0 or sound.get("wave") == "clip":
        return None
    copy = dict(sound)
    copy["volume"] = sound["volume"] * amount
    layer = sound.get("layer")
    if layer:
        copy["layer"] = dict(layer)
        copy["layer"]["volume"] = layer["volume"] * amount
    return copy
