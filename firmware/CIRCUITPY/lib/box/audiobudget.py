# How long one block of sound has to be, so a garbage collection cannot make the sound drop out.
#
# The sound card plays one block while the next is made, and the next one cannot be made during a garbage
# collection. So a block has to outlast the collection, with a little room to make the next block afterwards.
# A short block gives tight timing, because a note can only start when a block starts.
#
# Measured on the first box (issue #23, docs/research-phase2.md): a collection takes about 14 ms, or about 29 ms
# when the collector's work list overflows and it has to trace everything twice. Which one a box gets depends on
# how much the project and the team's code keep in memory.
#
# Pure logic: no hardware, so it is tested on CPython. hw.py builds the mixer; engine.py times each collection and
# says so when one does not fit.

RATE = 22050                 # samples a second, 16-bit mono
REFILL_MS = 3                # room to make the next block once the collection ends (it takes about 2 ms)

# The mixer buffer for each firmware. Stock CircuitPython: 46 ms blocks, because one long list in team code can double a
# collection there (27 ms, docs/research-phase2.md). The event firmware (firmware/cpfork, built with FREEZE=1): 23 ms
# blocks. Its bigger work list stops that doubling and the frozen box code makes each collection shorter, and in real
# use on the first box it had no dropouts and sounded tighter in blind listening (docs/research-phase3a.md).
STOCK_MIX_BYTES = 4096
EVENT_MIX_BYTES = 2048


def block_ms(buffer_bytes):
    """How long one block lasts. The mixer splits its buffer into two blocks, and a sample is two bytes."""
    return buffer_bytes * 250 // RATE


def fits(gc_ms, buffer_bytes):
    """True if a collection of gc_ms can finish, and the next block be made, before a block runs out."""
    return gc_ms + REFILL_MS < block_ms(buffer_bytes)



def event_firmware(out, module_file):
    """True on the event firmware, judged by two things it has and stock CircuitPython does not.
    out: the audio output. Patch 0001 gives I2SOut a dma_refill_recoveries count (an int); stock has no such attribute.
    module_file: __file__ of a box module. Frozen code has a path inside the firmware ("box/hw.py"); code loaded from
    the drive has one that starts with "/" ("/lib/box/hw.py"). The research build without frozen code keeps 46 ms
    blocks: its collections were too long for 23 ms (20 ms with a 1,000-item list)."""
    try:
        count = getattr(out, "dma_refill_recoveries", None)
    except (RuntimeError, ValueError):            # a deinitialised output: say stock, the safe choice
        return False
    if not isinstance(count, int) or isinstance(count, bool):
        return False
    return isinstance(module_file, str) and module_file != "" and not module_file.startswith("/")


def mix_bytes(out, module_file):
    """The mixer buffer to ask for first: EVENT_MIX_BYTES on the event firmware, STOCK_MIX_BYTES everywhere else."""
    return EVENT_MIX_BYTES if event_firmware(out, module_file) else STOCK_MIX_BYTES
