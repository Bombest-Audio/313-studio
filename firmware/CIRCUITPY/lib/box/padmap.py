# Pad numbers. Pure Python, so CPython tests can reach it.
#
# The keypad matrix counts pads row by row from the top-left corner (key_number 0 is top-left, 15 is bottom-right).
# The box counts from the bottom-left: pad 0 is bottom-left, then left to right, then up a row.
#
#   matrix key_number        box pad number
#    0  1  2  3               12 13 14 15
#    4  5  6  7                8  9 10 11
#    8  9 10 11                4  5  6  7
#   12 13 14 15                0  1  2  3
#
# Only the row flips. The column stays, so the left and right thumb halves (columns 0-1 and 2-3) are the same pads.
# The map is its own inverse, so one function does both directions.

ROWS = 4
COLS = 4


def pad_from_key(key_number):
    """Matrix key number in, box pad number out (and the other way round)."""
    return (ROWS - 1 - key_number // COLS) * COLS + key_number % COLS
