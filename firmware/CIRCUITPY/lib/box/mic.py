# Recording from the box's own microphone into a WAV file. Pure Python: the pieces that decide what goes in the file
# are tested on CPython. Hardware.record_samples (hw.py) opens the mic and hands it to record().
# Two seconds is 88 KB in one piece, so everything here works inside the one buffer the mic filled: no copies, no
# lists of samples.
import gc
import os
import struct
from array import array

RATE = 22050             # the mixer plays only this rate (hw.RATE), so record at it
SECONDS = 2
SAMPLES = RATE * SECONDS
SETTLE = RATE // 10      # the mic's first tenth of a second drifts: recorded, then recorded over
MAX_PARTS = 50           # a take in more pieces than this is a mic that is not working
MAX_NAME = 24

BLOCK = 126              # samples looked at in one go (6 ms). Their sum stays a small int on the box
SILENT = 120             # no peak above this is only hiss: the mic's own reaches about 75
QUIET = 24               # the take starts and ends where it is louder than its peak / QUIET
TAIL = 8                 # blocks kept after the last loud one, so a sound can die away
PEAK = 29490             # a take is levelled to 90% of full volume...
MAX_GAIN = 64            # ...but never made louder than this many times, or a quiet room is a roar


def clean_name(name):
    """A safe file name (letters, numbers, underscore), or None. Stops "../" tricks from the live link."""
    if not isinstance(name, str) or not 0 < len(name) <= MAX_NAME:
        return None
    return name if all(c.islower() or c.isdigit() or c == "_" for c in name) else None


def clean_clip_name(name):
    """Recording identifiers already in a project use the app's 40-character ASCII file-name contract."""
    if not isinstance(name, str) or not 0 < len(name) <= 40:
        return None
    return name if all(c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in name) else None


def wav_header(sample_count, rate=RATE):
    """The 44 bytes at the start of a mono 16-bit WAV file."""
    data = sample_count * 2
    return (b"RIFF" + struct.pack("<I", 36 + data) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
            + b"data" + struct.pack("<I", data))


def room():
    """An empty take: two seconds, or one when the box has no 88 KB in one piece. MemoryError when it has neither."""
    gc.collect()
    try:
        return array("H", [0]) * SAMPLES
    except MemoryError:
        gc.collect()
        return array("H", [0]) * (SAMPLES // 2)


def record(pdm):
    """Fill a take from the mic. PDMIn.record() stops early if anything holds it up for 90 millionths of a second, and
    says how many samples it got, so carry on from there. Returns (samples, how many times it was held up)."""
    take = memoryview(room())
    pdm.record(take, SETTLE)
    got = parts = 0
    while got < len(take) and parts < MAX_PARTS:
        got += pdm.record(take[got:], len(take) - got)
        parts += 1
    return take[:got], parts - 1


def to_clip(raw, volume=1):
    """Turn a take into a clip, in place. The mic gives unsigned samples around the middle: take the middle off, cut
    the quiet at both ends (so a clap lands on the beat), level it, and fade the end. raw is an array('H') or a
    memoryview of one. volume (0..1) goes into the clip, because the box plays a clip as loud as its file is.
    Returns the part to keep, as the bytes of signed samples, or None if nothing was heard."""
    view = memoryview(raw)
    blocks = len(view) // BLOCK
    if not blocks:
        return None
    middle = sum([sum(view[i * BLOCK:(i + 1) * BLOCK]) // BLOCK for i in range(blocks)]) // blocks
    peaks = []
    for i in range(blocks):
        block = view[i * BLOCK:(i + 1) * BLOCK]
        peaks.append(max(max(block) - middle, middle - min(block)))
    peak = max(peaks)
    if peak < SILENT:
        return None
    gate = max(SILENT, peak // QUIET)
    loud = [i for i in range(blocks) if peaks[i] >= gate]
    start = max(0, loud[0] - 1) * BLOCK              # one block early, for the front edge of the sound
    end = min(blocks, loud[-1] + 1 + TAIL) * BLOCK
    # In 256ths: whole numbers are quick and make no garbage
    gain = min(int(PEAK * volume) * 256 // peak, MAX_GAIN * 256)
    for i in range(start, end):
        view[i] = ((view[i] - middle) * gain >> 8) & 0xFFFF
    for i in range(BLOCK):                           # the last block fades out, so the end does not click
        at = end - 1 - i
        value = view[at]
        view[at] = ((value - 65536 if value > 32767 else value) * i // BLOCK) & 0xFFFF
    return view[start:end]


def clip_path(root, name):
    return "%s/sounds/%s.wav" % (root, name)


def _exists(path):
    try:
        os.stat(path)
        return True
    except OSError as error:
        if error.args and error.args[0] == 2:
            return False
        raise


def has_clip(root, name):
    return _exists(clip_path(root, name))


def erase_clip(root, name):
    """Raises OSError if there is a clip and the disk will not let it go."""
    path = clip_path(root, name)
    _mark_box_clip(path)
    for candidate in (path + ".bak", path):
        if _exists(candidate):
            os.remove(candidate)


def _mark_box_clip(path):
    # Save to box must not overwrite a take (or resurrect an erased one) with an old Chromebook copy.
    folder = path.rsplit("/", 1)[0]
    if not _exists(folder):
        os.mkdir(folder)
    with open(path + ".box", "wb"):
        pass


def recover_clips(root):
    """Complete or roll back interrupted replacements before student code can play recordings."""
    folder = root + "/sounds"
    if not _exists(folder):
        return
    for file in os.listdir(folder):
        if file.endswith(".wav.bak") and clean_clip_name(file[:-8]):
            _recover(folder + "/" + file[:-4])


def _recover(path):
    backup = path + ".bak"
    if _exists(backup):
        if _exists(path):
            os.remove(backup)
        else:
            os.rename(backup, path)


def write_clip(root, name, clip):
    """Write a clip to <root>/sounds/<name>.wav, making the folder first. Raises OSError if the disk says no. It goes to
    a .tmp file first, so a disk with no room for both leaves the recording that was there alone."""
    try:
        os.mkdir(root + "/sounds")
    except OSError:
        pass                            # already there
    path = clip_path(root, name)
    backup = path + ".bak"
    _recover(path)
    try:
        with open(path + ".tmp", "wb") as f:
            header = wav_header(len(clip))
            if f.write(header) != len(header) or f.write(clip) != len(clip) * 2:
                raise OSError("incomplete recording write")
    except OSError:
        _remove(path + ".tmp")
        raise
    # FAT cannot rename over an existing file. Keep the previous take until the new one is installed.
    try:
        _mark_box_clip(path)
        if has_clip(root, name):
            os.rename(path, backup)
        try:
            os.rename(path + ".tmp", path)
        except OSError:
            if _exists(backup):
                os.rename(backup, path)
            raise
    finally:
        _remove(path + ".tmp")
    _remove(backup)


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass                            # it was never there
