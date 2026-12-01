"""Make one UF2 per board that holds the firmware AND a ready CIRCUITPY drive, so one copy flashes a whole box.

    python3 firmware/cpfork/full_uf2.py <release-dir> <saved-lib> [out-dir]

<release-dir> is what release.sh wrote (the board UF2s, their .txt manifests and the 313box-<sha12>-CIRCUITPY folder).
<saved-lib> is the saved `lib` folder (docs/flashing.md). For each board UF2 in the release it writes, in out-dir
(default: <release-dir>/full):

    313box-<sha12>-cp<ver>-<board>-full.uf2    the firmware blocks, unchanged, then the drive image blocks
    313box-<sha12>-cp<ver>-<board>-full.json   what the web flasher reads: sha256, size, board, commit, ranges
    index.json                                 the boards in this folder, for the web flasher

The drive image is laid out the way CircuitPython's own f_mkfs lays out a fresh CIRCUITPY drive (lib/oofatfs/ff.c
in the fork, called from supervisor/shared/filesystem.c without FM_SFD): an MBR with one FAT12 partition at sector 63,
1 reserved sector, 1 FAT, 512 root entries, 2 sectors per cluster. The boot sectors match f_mkfs byte for byte except
the volume serial. CircuitPython mounts it as it is and never formats it again (fatfs_check/ proves this with the
fork's FatFs code). Where the drive sits in flash comes from the fork:
ports/raspberrypi/mpconfigport.h puts it at CIRCUITPY_FIRMWARE_SIZE + 4 KiB (the NVM sector) and it runs to the end
of the flash chip (supervisor/internal_flash.c). Both boards have a 4 MiB W25Q32 (EXTERNAL_FLASH_DEVICES).

Only the 4 KiB flash sectors the drive actually uses are in the UF2. The rest of the drive area keeps whatever it held,
which is fine: the new FAT marks it free. The NVM sector between firmware and drive is never written.

The file checks (manifest sha256, drive files, required libraries, no lib/box) are the ones flash_box.py uses.
Pure Python, no hardware. Tested in firmware/tests/test_full_uf2.py.
"""
import datetime
import hashlib
import json
import os
import re
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import flash_box  # noqa: E402

XIP_BASE = 0x10000000
FLASH_BYTES = 4 * 1024 * 1024          # W25Q32 on both boards
NVM_BYTES = 4 * 1024                   # CIRCUITPY_INTERNAL_NVM_SIZE
FLASH_SECTOR = 4096                    # the smallest erase
SECTOR = 512                           # FILESYSTEM_BLOCK_SIZE
RP2350_ARM_S = 0xE48BFF59              # UF2 family of every block in the release
UF2_MAGIC0, UF2_MAGIC1, UF2_END = 0x0A324655, 0x9E5D5157, 0x0AB16F30
UF2_FAMILY_PRESENT = 0x00002000

# CIRCUITPY_FIRMWARE_SIZE per board: mpconfigport.h default, or the board's mpconfigboard.mk CFLAGS.
FIRMWARE_BYTES = {
    "waveshare_rp2350_plus": 1020 * 1024,
    "raspberry_pi_pico2_w": 1536 * 1024,
}
# The words the web page shows next to each image.
BOARD_LABELS = {
    "waveshare_rp2350_plus": "Pico 2 (or RP2350-Plus)",
    "raspberry_pi_pico2_w": "Pico 2 W",
}

# CircuitPython writes these on a fresh drive (supervisor/shared/filesystem.c) so a Mac or Linux desktop does not
# litter the drive. Same here, so the image matches a drive CircuitPython made itself.
MARKER_FILES = (".fseventsd/no_log", ".metadata_never_index", ".Trashes", ".Trash-1000")

ATTR_DIR, ATTR_ARCHIVE, ATTR_VOLUME, ATTR_LFN = 0x10, 0x20, 0x08, 0x0F
NT_LOWER_BASE, NT_LOWER_EXT = 0x08, 0x10
SFN_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789$%'-_@~`!(){}^#&")


class BuildError(Exception):
    pass


def drive_area(board: str) -> tuple[int, int]:
    """(flash offset, bytes) of the CIRCUITPY drive on this board."""
    if board not in FIRMWARE_BYTES:
        raise BuildError("no drive layout known for board %s" % board)
    start = FIRMWARE_BYTES[board] + NVM_BYTES
    return start, FLASH_BYTES - start


# ---------------------------------------------------------------- FAT12, the way oofatfs f_mkfs makes it

def geometry(total_sectors: int) -> dict:
    """The numbers f_mkfs(FM_FAT, au=0) picks for a volume this size, with n_fats = 1 and 512 root entries."""
    if not 0x1000 <= total_sectors < 0x10000:
        raise BuildError("drive of %d sectors is outside the FAT12 range this builder makes" % total_sectors)
    cst = (1, 4, 16, 64, 256, 512)
    per_cluster, n = 1, total_sectors // 0x1000
    for limit in cst:
        if limit > n:
            break
        per_cluster <<= 1
    clusters = total_sectors // per_cluster
    if clusters > 4085:
        raise BuildError("drive too big for FAT12 at %d sectors per cluster" % per_cluster)
    fat_sectors = ((clusters * 3 + 1) // 2 + 3 + SECTOR - 1) // SECTOR
    root_entries = 512
    root_sectors = root_entries * 32 // SECTOR
    data_start = 1 + fat_sectors + root_sectors
    clusters = (total_sectors - data_start) // per_cluster
    return {"total": total_sectors, "per_cluster": per_cluster, "fat_sectors": fat_sectors,
            "root_entries": root_entries, "root_start": 1 + fat_sectors, "data_start": data_start,
            "clusters": clusters}


def dos_time(when: datetime.datetime) -> tuple[int, int]:
    date = ((when.year - 1980) << 9) | (when.month << 5) | when.day
    time = (when.hour << 11) | (when.minute << 5) | (when.second // 2)
    return date, time


def short_name(name: str, taken: set) -> tuple[bytes, int, bool]:
    """(11-byte 8.3 name, NT case flags, needs a long name). Plain names like boot.py keep their case with the NT
    flags, the way FatFs stores them. Others get NAME~N and a long name entry."""
    base, dot, ext = name.rpartition(".") if "." in name[1:] else (name, "", "")
    plain = (1 <= len(base) <= 8 and len(ext) <= 3 and all(c.upper() in SFN_CHARS for c in base + ext)
             and (base.islower() or base.isupper() or not any(c.isalpha() for c in base))
             and (ext.islower() or ext.isupper() or not any(c.isalpha() for c in ext)))
    if plain:
        sfn = (base.upper().ljust(8) + ext.upper().ljust(3)).encode("ascii")
        if sfn not in taken:
            flags = (NT_LOWER_BASE if base.islower() else 0) | (NT_LOWER_EXT if ext.islower() else 0)
            return sfn, flags, False
    clean = lambda s: "".join(c for c in s.upper() if c in SFN_CHARS)  # noqa: E731
    stem, tail = clean(base.lstrip(".")) or "_", clean(ext)[:3]
    for number in range(1, 1000000):
        mark = "~%d" % number
        sfn = ((stem[:8 - len(mark)] + mark).ljust(8) + tail.ljust(3)).encode("ascii")
        if sfn not in taken:
            return sfn, 0, True
    raise BuildError("too many similar names: %s" % name)


def lfn_checksum(sfn: bytes) -> int:
    total = 0
    for byte in sfn:
        total = (((total & 1) << 7) + (total >> 1) + byte) & 0xFF
    return total


def lfn_entries(name: str, sfn: bytes) -> list[bytes]:
    """The long name entries, in the order they sit on disk (last part first)."""
    units = list(name.encode("utf-16-le"))
    chars = [units[i] | (units[i + 1] << 8) for i in range(0, len(units), 2)]
    if len(chars) > 255:
        raise BuildError("name too long: %s" % name)
    if len(chars) % 13:
        chars += [0x0000] + [0xFFFF] * (12 - len(chars) % 13)
    check = lfn_checksum(sfn)
    parts = [chars[i:i + 13] for i in range(0, len(chars), 13)]
    out = []
    for order, part in enumerate(parts, 1):
        seq = order | (0x40 if order == len(parts) else 0)
        entry = struct.pack("<B10sBBB12sH4s", seq, _u16(part[0:5]), ATTR_LFN, 0, check, _u16(part[5:11]), 0,
                            _u16(part[11:13]))
        out.append(entry)
    return out[::-1]


def _u16(values: list[int]) -> bytes:
    return b"".join(struct.pack("<H", v) for v in values)


def dir_entry(sfn: bytes, attr: int, nt: int, cluster: int, size: int, stamp: tuple[int, int]) -> bytes:
    date, time = stamp
    return struct.pack("<11sBBBHHHHHHHI", sfn, attr, nt, 0, time, date, date, 0, time, date, cluster, size)


class Node:
    def __init__(self, name: str, data: bytes | None) -> None:
        self.name, self.data = name, data          # data None: a folder
        self.children: dict[str, "Node"] = {}
        self.cluster = 0


VOLUME_START = 63                      # f_mkfs without FM_SFD: b_vol = 63


def mbr(volume_sectors: int, system: int = 0x01) -> bytes:
    """The partition table f_mkfs writes for a new single partition (system 0x01: FAT12)."""
    out = bytearray(SECTOR)
    cylinder = (VOLUME_START + volume_sectors) // (63 * 255)
    out[446:462] = struct.pack("<BBBBBBBBII", 0, 1, 1, 0, system, 254, ((cylinder >> 2) & 0xC0) | 63,
                               cylinder & 0xFF, VOLUME_START, volume_sectors)
    out[510:512] = b"\x55\xAA"
    return bytes(out)


def build_image(files: dict[str, bytes], device_sectors: int, when: datetime.datetime, serial: int,
                label: str = "CIRCUITPY") -> tuple[bytes, int]:
    """A drive image of device_sectors holding files (path -> bytes, '/' separated): MBR, then a FAT12 volume at
    sector 63. Returns (image, bytes in use from the start). Everything after the used length is zero in the image
    and may be left out of flash."""
    total_sectors = device_sectors - VOLUME_START
    geo = geometry(total_sectors)
    stamp = dos_time(when)
    cluster_bytes = geo["per_cluster"] * SECTOR
    root = Node("", None)
    for path in sorted(files):
        parts = path.split("/")
        if any(not part or part.endswith((" ", ".")) or
               any(ord(c) < 32 or c in '<>:"|?*\\' for c in part) for part in parts):
            raise BuildError("bad path on the drive: %r" % path)
        here = root
        for part in parts[:-1]:
            key = part.casefold()
            child = here.children.get(key)
            if child is None:
                child = here.children[key] = Node(part, None)
            elif child.data is not None or child.name != part:
                raise BuildError("conflicting drive path: %s" % path)
            here = child
        key = parts[-1].casefold()
        if key in here.children:
            raise BuildError("two files with the name %s" % path)
        here.children[key] = Node(parts[-1], files[path])

    fat = [0] * (geo["clusters"] + 2)
    fat[0], fat[1] = 0xFF8, 0xFFF
    data = bytearray()
    next_cluster = 2

    def allocate(length: int) -> int:
        nonlocal next_cluster
        count = (length + cluster_bytes - 1) // cluster_bytes
        if count == 0:
            return 0
        first = next_cluster
        if first + count - 2 > geo["clusters"]:
            raise BuildError("the files do not fit on the drive")
        for n in range(first, first + count):
            fat[n] = n + 1 if n < first + count - 1 else 0xFFF
        next_cluster += count
        data.extend(bytes(count * cluster_bytes))
        return first

    def put(cluster: int, payload: bytes) -> None:
        at = (cluster - 2) * cluster_bytes
        data[at:at + len(payload)] = payload

    def place(node: Node, parent_cluster: int) -> bytes:
        """Allocate space for a directory, then build its entries and children."""
        listing = []
        taken = set()
        for child in sorted(node.children.values(), key=lambda c: c.name):
            sfn, nt, needs_long_name = short_name(child.name, taken)
            taken.add(sfn)
            long_entries = lfn_entries(child.name, sfn) if needs_long_name else []
            listing.append((child, sfn, nt, long_entries))

        count = sum(len(long_entries) + 1 for _, _, _, long_entries in listing)
        raw = bytearray()
        if node is root:
            if count + 1 > geo["root_entries"]:
                raise BuildError("too many entries at the top of the drive")
        else:
            node.cluster = allocate((count + 2) * 32)
            raw += dir_entry(b".          ", ATTR_DIR, 0, node.cluster, 0, stamp)
            raw += dir_entry(b"..         ", ATTR_DIR, 0, parent_cluster, 0, stamp)

        # File clusters come before child directories, matching the established image layout.
        for child, _, _, _ in listing:
            if child.data is not None:
                child.cluster = allocate(len(child.data))
                if child.data:
                    put(child.cluster, child.data)
        for child, sfn, nt, long_entries in listing:
            if child.data is None:
                place(child, node.cluster)
                attr, size = ATTR_DIR, 0
            else:
                attr, size = ATTR_ARCHIVE, len(child.data)
            raw += b"".join(long_entries)
            raw += dir_entry(sfn, attr, nt, child.cluster, size, stamp)
        if node is not root:
            put(node.cluster, raw)
        return bytes(raw)

    root_raw = place(root, 0)
    volume = label.upper().ljust(11)[:11].encode("ascii")
    root_raw = dir_entry(volume, ATTR_VOLUME, 0, 0, 0, stamp) + root_raw

    boot = bytearray(SECTOR)
    boot[0:11] = b"\xEB\xFE\x90MSDOS5.0"
    struct.pack_into("<HBHBHHBHHHII", boot, 11, SECTOR, geo["per_cluster"], 1, 1, geo["root_entries"],
                     total_sectors, 0xF8, geo["fat_sectors"], 63, 255, VOLUME_START, 0)
    struct.pack_into("<BBBI11s8s", boot, 36, 0x80, 0, 0x29, serial & 0xFFFFFFFF, b"NO NAME    ", b"FAT     ")
    boot[510:512] = b"\x55\xAA"

    fat_raw = bytearray(geo["fat_sectors"] * SECTOR)
    for n in range(0, len(fat), 2):
        a = fat[n]
        b = fat[n + 1] if n + 1 < len(fat) else 0
        at = n * 3 // 2
        fat_raw[at:at + 3] = bytes((a & 0xFF, ((a >> 8) & 0x0F) | ((b & 0x0F) << 4), (b >> 4) & 0xFF))

    head = bytes(boot) + bytes(fat_raw) + root_raw.ljust(geo["root_entries"] * 32, b"\0")
    assert len(head) == geo["data_start"] * SECTOR
    image = mbr(total_sectors) + bytes((VOLUME_START - 1) * SECTOR) + head + bytes(data)
    used = len(image)
    return image.ljust(device_sectors * SECTOR, b"\0"), used


# ---------------------------------------------------------------- UF2

def read_uf2(raw: bytes) -> list[tuple[int, bytes]]:
    """(flash address, 256-byte payload) for every block. Checks magic, family and block size."""
    if not raw or len(raw) % 512:
        raise BuildError("not a UF2 file")
    blocks = []
    pages, numbers = set(), set()
    count = len(raw) // 512
    for at in range(0, len(raw), 512):
        m0, m1, flags, addr, size, number, total, family = struct.unpack_from("<8I", raw, at)
        end, = struct.unpack_from("<I", raw, at + 508)
        if (m0, m1, end) != (UF2_MAGIC0, UF2_MAGIC1, UF2_END):
            raise BuildError("block %d is not a UF2 block" % (at // 512))
        if flags & 1 or not flags & UF2_FAMILY_PRESENT or family != RP2350_ARM_S or size != 256 or addr % 256:
            raise BuildError("block %d is not an RP2350 flash block" % (at // 512))
        if addr in pages or number in numbers or number >= count or total != count:
            raise BuildError("UF2 has duplicate pages or inconsistent block numbers")
        pages.add(addr)
        numbers.add(number)
        blocks.append((addr, raw[at + 32:at + 32 + 256]))
    return blocks


def write_uf2(blocks: list[tuple[int, bytes]]) -> bytes:
    out = bytearray()
    for number, (addr, payload) in enumerate(blocks):
        block = struct.pack("<8I", UF2_MAGIC0, UF2_MAGIC1, UF2_FAMILY_PRESENT, addr, 256, number, len(blocks),
                            RP2350_ARM_S) + payload.ljust(476, b"\0") + struct.pack("<I", UF2_END)
        out += block
    return bytes(out)


def combine(firmware_uf2: bytes, board: str, image: bytes, used: int) -> tuple[bytes, list[list[int]]]:
    """The full UF2, and the flash ranges it writes as [[start, length], ...] in XIP addresses."""
    start, size = drive_area(board)
    if len(image) != size:
        raise BuildError("image is %d bytes, the drive is %d" % (len(image), size))
    if not 0 < used <= size:
        raise BuildError("used drive size is outside the image")
    blocks = read_uf2(firmware_uf2)
    nvm = XIP_BASE + start - NVM_BYTES
    top = max(addr for addr, _ in blocks) + 256
    if min(addr for addr, _ in blocks) != XIP_BASE or top > nvm:
        raise BuildError("the firmware is outside its flash region (ends at 0x%x)" % top)
    span = (used + FLASH_SECTOR - 1) // FLASH_SECTOR * FLASH_SECTOR
    for offset in range(0, span, 256):
        blocks.append((XIP_BASE + start + offset, image[offset:offset + 256]))
    return write_uf2(blocks), ranges([addr for addr, _ in blocks])


def ranges(addresses: list[int]) -> list[list[int]]:
    out: list[list[int]] = []
    for addr in sorted(addresses):
        if out and out[-1][0] + out[-1][1] == addr:
            out[-1][1] += 256
        else:
            out.append([addr, 256])
    return out


# ---------------------------------------------------------------- the release

def built_date(manifest_text: str) -> datetime.datetime:
    found = re.search(r"^built: (\d{4})-(\d\d)-(\d\d) (\d\d):(\d\d) UTC$", manifest_text, re.M)
    if not found:
        return datetime.datetime(2026, 1, 1)
    return datetime.datetime(*(int(x) for x in found.groups()))


def drive_files(release_files: dict[str, bytes]) -> dict[str, bytes]:
    files = dict(release_files)
    for path in MARKER_FILES:
        files.setdefault(path, b"")
    return files


def build_board(uf2_path: str, lib: str, out: str) -> dict:
    try:
        release = flash_box.load_release(uf2_path, lib)
    except flash_box.Stop as stop:
        raise BuildError("%s %s" % (stop.what, stop.next_step)) from stop
    manifest = release.manifest
    with open(uf2_path[:-len(".uf2")] + ".txt", encoding="utf-8") as f:
        when = built_date(f.read())
    files = drive_files(release.files)
    start, size = drive_area(manifest.board)
    serial = int.from_bytes(hashlib.sha256(manifest.sha256.encode()).digest()[:4], "little")
    image, used = build_image(files, size // SECTOR, when, serial)
    full, written = combine(release.uf2, manifest.board, image, used)
    stem = "313box-%s-cp%s-%s-full" % (manifest.commit[:12], manifest.circuitpython, manifest.board)
    with open(os.path.join(out, stem + ".uf2"), "wb") as f:
        f.write(full)
    info = {
        "file": stem + ".uf2",
        "board": manifest.board,
        "label": BOARD_LABELS.get(manifest.board, manifest.board),
        "sha256": hashlib.sha256(full).hexdigest(),
        "bytes": len(full),
        "commit": manifest.commit,
        "circuitpython": manifest.circuitpython,
        "firmware": manifest.firmware,
        "firmware_sha256": manifest.sha256,
        "drive_offset": start,
        "drive_bytes": size,
        "drive_used_bytes": used,
        "drive_files": len(files),
        "flash_ranges": written,
    }
    with open(os.path.join(out, stem + ".json"), "w", encoding="utf-8") as f:
        json.dump(info, f, indent=2)
        f.write("\n")
    return info


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    release, lib = argv[0], argv[1]
    out = argv[2] if len(argv) == 3 else os.path.join(release, "full")
    try:
        names = sorted(n for n in os.listdir(release) if re.fullmatch(r"313box-[0-9a-f]{12}-cp.+\.uf2", n)
                       and not n.endswith("-full.uf2"))
        if not names:
            raise BuildError("No board UF2 in %s" % release)
        os.makedirs(out, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out) as staging:
            boards = {}
            for name in names:
                info = build_board(os.path.join(release, name), lib, staging)
                board = info["board"]
                if board in boards:
                    raise BuildError("more than one firmware file for %s" % board)
                boards[board] = info
            if len({info["commit"] for info in boards.values()}) != 1:
                raise BuildError("the board files must come from the same release commit")
            index = {"boards": [{k: info[k] for k in ("board", "label", "file", "sha256", "bytes", "commit")}
                                for info in boards.values()]}
            with open(os.path.join(staging, "index.json"), "w", encoding="utf-8") as f:
                json.dump(index, f, indent=2)
                f.write("\n")
            for info in boards.values():
                for name in (info["file"], info["file"][:-len(".uf2")] + ".json"):
                    os.replace(os.path.join(staging, name), os.path.join(out, name))
                print("%s  %s  %d bytes, drive %d of %d bytes used" %
                      (info["sha256"], info["file"], info["bytes"], info["drive_used_bytes"], info["drive_bytes"]))
            os.replace(os.path.join(staging, "index.json"), os.path.join(out, "index.json"))
    except (BuildError, OSError, ValueError) as problem:
        print("Stopped: %s" % problem, file=sys.stderr)
        return 1
    print("Wrote %s" % os.path.join(out, "index.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
