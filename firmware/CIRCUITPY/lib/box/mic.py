# Recording from the box's own microphone into a WAV file. Pure Python: the pieces that decide what goes in the file
# are tested on CPython. Hardware.record_clip (hw.py) fills the sample buffer from the PDM mic.
import os
import struct
from array import array

RATE = 16000
SECONDS = 2
SAMPLES = RATE * SECONDS
MAX_NAME = 24


def clean_name(name):
    """A safe file name (letters, numbers, underscore), or None. Stops "../" tricks from the live link."""
    if not isinstance(name, str) or not 0 < len(name) <= MAX_NAME:
        return None
    return name if all(c.islower() or c.isdigit() or c == "_" for c in name) else None


def wav_header(sample_count, rate=RATE):
    """The 44 bytes at the start of a mono 16-bit WAV file."""
    data = sample_count * 2
    return (b"RIFF" + struct.pack("<I", 36 + data) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", data))


def to_clip(raw):
    """PDM mics give unsigned samples around the middle. Make them signed, remove the offset, and level the peak
    to 90% of full volume so quiet rooms still make an audible clip. Returns an array('h') (or None if silent)."""
    n = len(raw)
    if n == 0:
        return None
    middle = sum(raw) // n
    centred = [s - middle for s in raw]
    peak = max(max(centred), -min(centred))
    if peak < 200:                      # nothing but hiss
        return None
    gain = 0.9 * 32767 / peak
    return array("h", [int(s * gain) for s in centred])


def clip_bytes(raw):
    """The finished WAV file as bytes, or None if the recording was silent."""
    clip = to_clip(raw)
    if clip is None:
        return None
    return wav_header(len(clip)) + clip.tobytes()


def write_clip(root, name, data):
    """Write a finished clip to <root>/sounds/<name>.wav, making the folder first. Raises OSError if the disk says no."""
    try:
        os.mkdir(root + "/sounds")
    except OSError:
        pass                            # already there
    with open("%s/sounds/%s.wav" % (root, name), "wb") as f:
        f.write(data)
