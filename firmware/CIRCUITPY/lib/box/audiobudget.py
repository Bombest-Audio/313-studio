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


def block_ms(buffer_bytes):
    """How long one block lasts. The mixer splits its buffer into two blocks, and a sample is two bytes."""
    return buffer_bytes * 250 // RATE


def fits(gc_ms, buffer_bytes):
    """True if a collection of gc_ms can finish, and the next block be made, before a block runs out."""
    return gc_ms + REFILL_MS < block_ms(buffer_bytes)

