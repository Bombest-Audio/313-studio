# The box volume, worked out for the last stage before the sound card. Pure Python.
# The path ends mixer -> loud -> I2S. The loud stage (hw._make_loud) is an audiofilters.Distortion that only boosts
# (pre_gain) and soft clips peaks before they reach the sound card.
# The mixer's voices sit at MIX_HEADROOM so the synth, the echo, the clips and the send can add up without the
# mixer clipping them first. The volume then lives in the loud stage's boost.
# Knob 3 is linear: half the knob is half the level (-6 dB), the whole knob is MAX_GAIN times the old full volume.
import math

MAX_GAIN = 4.0            # full volume, against the old full volume (mixer level 1.0): +12 dB. Tuned by ear on box 1
MIXER_VOICES = 3          # synth, recorded clips, and the effects send
MIX_HEADROOM = 1 / MIXER_VOICES
FLOOR_DB = -60.0          # the least boost Distortion takes
CEILING_DB = 60.0         # the most boost Distortion takes
DB_PER_LN = 20 / math.log(10)   # CircuitPython's math has no log10, so dB = DB_PER_LN * ln(gain)


def pre_gain_db(level):
    """The loud stage's boost in dB for a level 0..1 (after the battery cap). Linear in the level: the boost makes
    up for the mixer's headroom, then multiplies by MAX_GAIN at full."""
    gain = level * MAX_GAIN / MIX_HEADROOM
    if gain <= 0:
        return FLOOR_DB
    return max(FLOOR_DB, min(CEILING_DB, DB_PER_LN * math.log(gain)))


def voice_level(has_loud, level):
    """Reserve enough headroom for all mixer voices. The mixer mutes at zero and carries the volume in dry mode."""
    return MIX_HEADROOM if has_loud and level > 0.0 else level
