"""Deciding what to burn into a board's one-time memory (OTP), for flash_box.py. Pure: no hardware here.
Design: docs/superpowers/specs/2026-11-25-box-serial-design.md. A burn cannot be undone, so anything that is not exactly
what this expects is a Stop.

Every row is read raw, 24 bits: 16 of data, 6 of error correction, 2 of polarity. picotool writes the error correction
itself, the same way ecc() here works it out, so a row that was burned right reads back exactly as expected."""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
OTP_ROWS = 4096
DUMP_BYTES = 4 * OTP_ROWS
CHIP_ID_ROWS = (3, 2, 1, 0)                  # highest first: how CircuitPython and USB print the chip's own number


def _load_serialno():
    """lib/box/serialno.py on its own, without the rest of the box code."""
    path = os.path.join(os.path.dirname(HERE), "CIRCUITPY", "lib", "box", "serialno.py")
    spec = importlib.util.spec_from_file_location("serialno", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


serialno = _load_serialno()
BURN_ROWS = range(serialno.ROW, serialno.ROW + serialno.ROWS)     # the only rows ever written


class Wrong(Exception):
    """The board's one-time memory is not as it should be."""


def ecc(value: int) -> int:
    """The 22 bits the chip stores for 16 bits of data (picotool 2.3.0, otp_calculate_ecc)."""
    parity = [bin(value & mask).count("1") & 1 for mask in (0xAD5B, 0x366D, 0xC78E, 0x07F0, 0xF800, 0xFFFF)]
    parity[5] ^= parity[0] ^ parity[1] ^ parity[2] ^ parity[3] ^ parity[4]
    return value | sum(bit << 16 + n for n, bit in enumerate(parity))


def rows(dump: bytes) -> list[int]:
    if len(dump) != DUMP_BYTES:
        raise Wrong("the one-time memory came back as %d bytes, not %d" % (len(dump), DUMP_BYTES))
    return [int.from_bytes(dump[at:at + 3], "little") for at in range(0, DUMP_BYTES, 4)]


def chip_id(dump: bytes) -> str:
    """The chip's own permanent number. Its rows carry error correction from the factory, so they also show that this
    program reads rows the way the chip writes them."""
    raw = [rows(dump)[row] for row in CHIP_ID_ROWS]
    if not any(raw) or any(ecc(row & 0xFFFF) != row for row in raw):
        raise Wrong("the chip's own number does not read cleanly")
    return "".join("%04X" % (row & 0xFFFF) for row in raw)


def held(dump: bytes) -> str | None:
    """The serial this board already has, or None."""
    rows(dump)
    return serialno.decode(dump[4 * serialno.ROW:4 * serialno.ROW + serialno.RAW_BYTES])


def missing(dump: bytes, serial: str) -> list[tuple[int, int]]:
    """The (row, value) pairs still to burn for this serial: all of them on a blank board, none when it is done, some
    when a burn was cut off. Raises Wrong if a row holds anything else."""
    have, to_burn = rows(dump), []
    for row, value in zip(BURN_ROWS, serialno.encode(serial)):
        if have[row] == 0 and value != 0:
            to_burn.append((row, value))
        elif have[row] != ecc(value):
            raise Wrong("row 0x%03x of the one-time memory already holds 0x%06x" % (row, have[row]))
    return to_burn
