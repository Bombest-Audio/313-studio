# The box's serial number, like 313-007, in the chip's one-time memory (OTP). Pure Python, so the flash tool uses it too.
# Design: docs/superpowers/specs/2026-11-25-box-serial-design.md. firmware/tools/flash_box.py burns it, once. The box only
# ever reads it.
#
# Five rows at the start of user page 48. A raw row is 4 bytes: 16 bits of data, then 6 bits of error correction.
ROW = 0xC00
ROWS = 5                       # 4 of text, 1 of checksum
RAW_ADDRESS = 0x40134000 + 4 * ROW   # OTP_DATA_RAW_BASE: reading a damaged row here gives bad bits, never a fault
RAW_BYTES = 4 * ROWS
FORMAT = 1                     # the first byte: how the rest is stored


def name(number):
    """The serial for a box number: 7 is "313-007"."""
    if not 1 <= number <= 999:
        raise ValueError("a box number is 1 to 999, not %s" % number)
    return "313-%03d" % number


def crc(data):
    """CRC-16/CCITT (start 0xFFFF), as one number."""
    value = 0xFFFF
    for byte in data:
        value ^= byte << 8
        for _ in range(8):
            value = (value << 1 ^ 0x1021 if value & 0x8000 else value << 1) & 0xFFFF
    return value


def encode(serial):
    """The five 16-bit row values that hold a serial."""
    data = bytes([FORMAT]) + serial.encode()
    if len(data) != 2 * (ROWS - 1) or not _good(serial):
        raise ValueError("not a serial: %s" % serial)
    return [data[i] | data[i + 1] << 8 for i in range(0, len(data), 2)] + [crc(data)]


def decode(raw):
    """The serial in RAW_BYTES bytes read from the chip, or None if there is none or it is damaged."""
    if len(raw) != RAW_BYTES:
        return None
    rows = [raw[i] | raw[i + 1] << 8 for i in range(0, RAW_BYTES, 4)]
    data = bytes([part for row in rows[:-1] for part in (row & 0xFF, row >> 8)])
    if data[0] != FORMAT or crc(data) != rows[-1]:
        return None
    try:
        serial = data[1:].decode()
    except UnicodeError:
        return None
    return serial if _good(serial) else None


def _good(serial):
    return len(serial) == 7 and serial[:4] == "313-" and all(c in "0123456789" for c in serial[4:]) and serial != "313-000"
