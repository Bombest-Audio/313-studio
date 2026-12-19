"""firmware/cpfork/full_uf2.py makes one UF2 per board with the firmware and a ready CIRCUITPY drive.
The drive is read back here with a small FAT reader written separately from the builder.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import datetime
import hashlib
import json
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "cpfork"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import full_uf2  # noqa: E402
from full_uf2 import BuildError  # noqa: E402
from test_flash_box import DRIVE_FILES, LIB_FILES, NAME, VERSION, manifest_text, put  # noqa: E402

PLUS, PICO2W = "waveshare_rp2350_plus", "raspberry_pi_pico2_w"
WHEN = datetime.datetime(2026, 11, 29, 22, 1)

# The first 62 bytes of the boot sector CircuitPython wrote on a real Waveshare RP2350-Plus (drive area erased, board
# booted, flash read back with picotool, 2026-12-01), with the volume serial (bytes 39-42) set to zero. No MBR: the
# volume starts at sector 0. The builder must match. The Pico 2 W has no measurement yet; the Pico 2 W test verifies the expected geometry for that drive size.
BOARD_VBR_PLUS = ("ebfe904d53444f53352e3000020201000100020018f80a003f00ff00010000000000000080002900000000"
                  "4e4f204e414d45202020204641542020202020")


def rp2350_uf2(size: int, start: int = 0x10000000) -> bytes:
    """A firmware UF2 with `size` bytes of program, each block's payload tagged with its address. The first block
    carries the CircuitPython version line flash_box.py looks for."""
    out = b""
    count = (size + 255) // 256
    for n in range(count):
        addr = start + 256 * n
        payload = (b"%08x" % addr) * 32
        if n == 0:
            payload = (b"\0" + VERSION.encode() + b"\0").ljust(256, b"\0")
        out += struct.pack("<8I", 0x0A324655, 0x9E5D5157, 0x2000, addr, 256, n, count, 0xE48BFF59)
        out += payload + b"\0" * 220 + struct.pack("<I", 0x0AB16F30)
    return out


# ---------------------------------------------------------------- an independent FAT12 reader

def read_drive(image: bytes) -> dict:
    """path -> bytes for every file, plus '<label>' -> the volume label. Follows the MBR like FatFs does."""
    assert image[510:512] == b"\x55\xaa"
    if image[0] in (0xEB, 0xE9):
        base = 0
    else:
        base = struct.unpack_from("<I", image, 446 + 8)[0]
    vbr = image[base * 512:(base + 1) * 512]
    bps, spc, rsv, nfat, nroot, tot16, _media, fatsz = struct.unpack_from("<HBHBHHBH", vbr, 11)
    assert bps == 512 and vbr[510:512] == b"\x55\xaa"
    fat_at = (base + rsv) * 512
    root_at = fat_at + nfat * fatsz * 512
    data_at = root_at + nroot * 32
    clusters = (tot16 - rsv - nfat * fatsz - nroot * 32 // 512) // spc
    assert clusters <= 4085, "not FAT12"
    fat = image[fat_at:fat_at + fatsz * 512]

    def next_of(n):
        pair = fat[n * 3 // 2] | (fat[n * 3 // 2 + 1] << 8)
        return pair >> 4 if n & 1 else pair & 0xFFF

    def chain(first):
        out = []
        while 2 <= first < 0xFF8:
            out.append(first)
            first = next_of(first)
        return out

    def cluster_bytes(first):
        size = spc * 512
        return b"".join(image[data_at + (n - 2) * size:data_at + (n - 1) * size] for n in chain(first))

    files = {}

    def walk(raw, prefix):
        long = []
        for at in range(0, len(raw), 32):
            entry = raw[at:at + 32]
            if entry[0] == 0:
                break
            if entry[0] == 0xE5:
                long = []
                continue
            attr = entry[11]
            if attr == 0x0F:
                part = entry[1:11] + entry[14:26] + entry[28:32]
                text = part.decode("utf-16-le").split("\0")[0].replace("￿", "")
                long.insert(0, text)
                continue
            name, ext = entry[0:8].decode().rstrip(), entry[8:11].decode().rstrip()
            if attr & 0x08:
                files["<label>"] = (name + ext)
                long = []
                continue
            if long:
                full = "".join(long)
            else:
                name = name.lower() if entry[12] & 0x08 else name
                ext = ext.lower() if entry[12] & 0x10 else ext
                full = name + ("." + ext if ext else "")
            long = []
            if full in (".", ".."):
                continue
            first = struct.unpack_from("<H", entry, 26)[0]
            size = struct.unpack_from("<I", entry, 28)[0]
            if attr & 0x10:
                walk(cluster_bytes(first), prefix + full + "/")
            else:
                files[prefix + full] = cluster_bytes(first)[:size]

    walk(image[root_at:data_at], "")
    return files


class Layout(unittest.TestCase):
    def test_drive_areas_come_from_the_fork_settings(self):
        self.assertEqual(full_uf2.drive_area(PLUS), (0x100000, 3 * 1024 * 1024))
        self.assertEqual(full_uf2.drive_area(PICO2W), (0x181000, 0x400000 - 0x181000))
        with self.assertRaises(BuildError):
            full_uf2.drive_area("raspberry_pi_pico")

    def test_fat12_geometry_for_both_drive_sizes(self):
        self.assertEqual(full_uf2.geometry(6144)["fat_sectors"], 10)
        self.assertEqual(full_uf2.geometry(6144)["per_cluster"], 2)
        self.assertEqual(full_uf2.geometry(5112)["fat_sectors"], 8)

    def test_plus_boot_sector_matches_the_real_board_except_the_serial(self):
        sectors = full_uf2.drive_area(PLUS)[1] // 512
        image, _ = full_uf2.build_image({"a.txt": b"x"}, sectors, WHEN, 0x12345678)
        vbr = bytearray(image[:62])
        self.assertEqual(vbr[39:43], struct.pack("<I", 0x12345678))
        vbr[39:43] = bytes(4)
        self.assertEqual(vbr.hex(), BOARD_VBR_PLUS)
        self.assertEqual(image[510:512], b"\x55\xaa")

    def test_pico2w_boot_sector_has_the_plus_shape_for_its_size(self):
        sectors = full_uf2.drive_area(PICO2W)[1] // 512
        image, _ = full_uf2.build_image({"a.txt": b"x"}, sectors, WHEN, 1)
        bps, spc, rsv, nfat, nroot, tot16, media, fatsz, _spt, _heads, hidden = struct.unpack_from("<HBHBHHBHHHI", image, 11)
        self.assertEqual((bps, spc, rsv, nfat, nroot, tot16, media, fatsz, hidden), (512, 2, 1, 1, 512, sectors, 0xF8, 8, 1))


class TheImage(unittest.TestCase):
    FILES = {
        "boot.py": b"print('boot')",
        "project.json": b'{"a": 1}',
        "CREDITS.txt": b"credits",
        "lib/adafruit_displayio_sh1106.mpy": b"m" * 3000,
        "lib/adafruit_display_text/__init__.mpy": b"",
        "lib/adafruit_display_text/label.mpy": b"label" * 700,
        "sounds/kit/kick_boom.wav": bytes(range(256)) * 40,
        ".fseventsd/no_log": b"",
        ".Trashes": b"",
    }

    def build(self, files=None, sectors=6144):
        return full_uf2.build_image(self.FILES if files is None else files, sectors, WHEN, 1)

    def test_every_file_reads_back_byte_for_byte(self):
        image, used = self.build()
        found = read_drive(image)
        self.assertEqual(found.pop("<label>"), "CIRCUITPY")
        self.assertEqual(found, self.FILES)
        self.assertEqual(len(image), 6144 * 512)
        self.assertFalse(any(image[used:]))

    def test_many_long_names_in_one_folder_stay_apart(self):
        files = {"lib/adafruit_long_name_number_%02d.mpy" % n: b"%d" % n for n in range(60)}
        found = read_drive(self.build(files)[0])
        found.pop("<label>")
        self.assertEqual(found, files)

    def test_same_input_same_bytes(self):
        self.assertEqual(self.build()[0], self.build()[0])

    def test_files_that_do_not_fit_stop_the_build(self):
        with self.assertRaises(BuildError):
            self.build({"big.bin": b"x" * (4 * 1024 * 1024)})

    def test_bad_paths_stop_the_build(self):
        for files in ({"../x": b""}, {"a//b": b""}, {"a": b"", "a/b": b""}, {"A.py": b"", "a.py": b""},
                      {"bad?.py": b""}, {"Lib/a": b"", "lib/b": b""}):
            with self.assertRaises(BuildError):
                self.build(files)


class TheUf2(unittest.TestCase):
    def test_firmware_unchanged_then_whole_drive_sectors(self):
        firmware = rp2350_uf2(5000)
        image, used = full_uf2.build_image({"code.py": b"x" * 9000}, 6144, WHEN, 1)
        full, written = full_uf2.combine(firmware, PLUS, image, used)
        blocks = full_uf2.read_uf2(full)
        self.assertEqual(blocks[:len(firmware) // 512], full_uf2.read_uf2(firmware))
        drive = [(a, p) for a, p in blocks if a >= 0x10100000]
        self.assertEqual(drive[0][0], 0x10100000)
        self.assertEqual(len(drive) * 256 % 4096, 0)
        self.assertGreaterEqual(len(drive) * 256, used)
        self.assertEqual(b"".join(p for _, p in drive), image[:len(drive) * 256])
        self.assertFalse(any(0x100FF000 <= a < 0x10100000 for a, _ in blocks), "the NVM sector is never written")
        for n, at in enumerate(range(0, len(full), 512)):
            self.assertEqual(struct.unpack_from("<II", full, at + 20), (n, len(blocks)))
        self.assertEqual(written, [[0x10000000, 5120], [0x10100000, len(drive) * 256]])

    def test_firmware_running_into_the_nvm_sector_is_refused(self):
        image, used = full_uf2.build_image({}, 6144, WHEN, 1)
        with self.assertRaises(BuildError):
            full_uf2.combine(rp2350_uf2(1020 * 1024 + 256), PLUS, image, used)

    def test_rejects_duplicate_and_truncated_firmware_blocks(self):
        raw = rp2350_uf2(512)
        duplicate = bytearray(raw)
        struct.pack_into("<I", duplicate, 512 + 12, 0x10000000)
        for malformed in (raw[:512], bytes(duplicate)):
            with self.assertRaises(BuildError):
                full_uf2.read_uf2(malformed)

    def test_not_an_rp2350_uf2_is_refused(self):
        bad = bytearray(rp2350_uf2(256))
        bad[28:32] = struct.pack("<I", 0xE48BFF56)          # RP2040
        for raw in (bytes(bad), b"", b"x" * 512):
            with self.assertRaises(BuildError):
                full_uf2.read_uf2(raw)


class FromARelease(unittest.TestCase):
    def test_a_release_folder_gives_a_full_uf2_and_its_json(self):
        with tempfile.TemporaryDirectory() as temp:
            releases, lib, out = (os.path.join(temp, n) for n in ("releases", "lib", "out"))
            stem = NAME + "-" + PLUS
            firmware = rp2350_uf2(3000)
            text = manifest_text(firmware).replace(NAME + ".uf2", stem + ".uf2") + "board: %s\n" % PLUS
            put(releases, {stem + ".uf2": firmware, stem + ".txt": text.encode()})
            put(os.path.join(releases, "313box-0123456789ab-CIRCUITPY"), DRIVE_FILES)
            put(lib, LIB_FILES)
            self.assertEqual(full_uf2.main([releases, lib, out]), 0)
            with open(os.path.join(out, "index.json")) as f:
                index = json.load(f)
            entry, = index["boards"]
            self.assertEqual(entry["board"], PLUS)
            with open(os.path.join(out, entry["file"]), "rb") as f:
                full = f.read()
            self.assertEqual(hashlib.sha256(full).hexdigest(), entry["sha256"])
            with open(os.path.join(out, stem + "-full.json")) as f:
                info = json.load(f)
            self.assertEqual(info["firmware_sha256"], hashlib.sha256(firmware).hexdigest())
            image = bytearray(info["drive_bytes"])
            for addr, payload in full_uf2.read_uf2(full):
                if addr >= 0x10000000 + info["drive_offset"]:
                    at = addr - 0x10000000 - info["drive_offset"]
                    image[at:at + 256] = payload
            found = read_drive(bytes(image))
            want = {**DRIVE_FILES, **{"lib/" + k: v for k, v in LIB_FILES.items()},
                    **{p: b"" for p in full_uf2.MARKER_FILES}}
            found.pop("<label>")
            self.assertEqual(found, want)

    def test_duplicate_board_keeps_published_release_intact(self):
        with tempfile.TemporaryDirectory() as temp:
            releases, lib, out = (os.path.join(temp, n) for n in ("releases", "lib", "out"))
            firmware = rp2350_uf2(3000)
            text = manifest_text(firmware)
            qualified = NAME + "-" + PLUS
            put(releases, {NAME + ".uf2": firmware, NAME + ".txt": text.encode()})
            put(os.path.join(releases, "313box-0123456789ab-CIRCUITPY"), DRIVE_FILES)
            put(lib, LIB_FILES)
            self.assertEqual(full_uf2.main([releases, lib, out]), 0)
            before = full_uf2.flash_box.read_tree(out)
            self.assertIn(qualified + "-full.uf2", before)
            put(releases, {qualified + ".uf2": firmware,
                           qualified + ".txt": text.replace(NAME + ".uf2", qualified + ".uf2").encode()})
            self.assertEqual(full_uf2.main([releases, lib, out]), 1)
            self.assertEqual(full_uf2.flash_box.read_tree(out), before)

    def test_a_release_that_fails_its_checks_writes_nothing(self):
        with tempfile.TemporaryDirectory() as temp:
            releases, lib, out = (os.path.join(temp, n) for n in ("releases", "lib", "out"))
            stem = NAME + "-" + PLUS
            text = manifest_text(rp2350_uf2(3000)).replace(NAME + ".uf2", stem + ".uf2")
            put(releases, {stem + ".uf2": rp2350_uf2(2000), stem + ".txt": text.encode()})
            put(os.path.join(releases, "313box-0123456789ab-CIRCUITPY"), DRIVE_FILES)
            put(lib, LIB_FILES)
            self.assertEqual(full_uf2.main([releases, lib, out]), 1)
            self.assertFalse(os.path.exists(os.path.join(out, "index.json")))


if __name__ == "__main__":
    unittest.main()
