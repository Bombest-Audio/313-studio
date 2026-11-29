"""Flash and check 313 Boxes, one at a time, on a Mac. docs/flashing.md is the page for the person doing it.

    python3 firmware/tools/flash_box.py RELEASE LIB --dry-run    # shows what it would do, writes nothing
    python3 firmware/tools/flash_box.py RELEASE LIB

RELEASE is the folder firmware/cpfork/release.sh wrote (or the .uf2 in it). LIB is the saved `lib` folder.

For each box it checks the release, flashes the board image, saves unknown drive files beside the log, copies the
release files and libraries, and reads them back. --bare checks the version over serial and logs FLASHED-UNCHECKED
before any PCB test. --check-only runs the PCB checks later and updates that row to PASS or FAIL.

What it will write to: the drive named RP2350 that holds INFO_UF2.TXT, and the drive named CIRCUITPY that holds a
boot_out.txt from a supported RP2350 board. Both must be FAT drives on USB. And five rows of the chip's one-time memory
(box_serial.BURN_ROWS), after the box number has been typed twice. Nothing else, and only with one box plugged in.

The top half of this file is decisions: plain functions with no hardware, tested in firmware/tests/test_flash_box.py.
`Mac` is the part that touches drives and serial ports. Not run on a real box yet.

Needs pyserial (pip install pyserial) and picotool (brew install picotool), except for --dry-run.
"""
import argparse
import csv
import datetime
import hashlib
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from typing import Callable, NamedTuple, TypeVar

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import box_check  # noqa: E402
import box_hands_steps  # noqa: E402
import box_serial  # noqa: E402

REQUIREMENTS = os.path.join(os.path.dirname(HERE), "requirements.txt")
BOOT, DRIVE = "RP2350", "CIRCUITPY"         # the two drive names this tool will write to
BOARD = "waveshare_rp2350_plus"
PICO2W = "raspberry_pi_pico2_w"
BOARD_CHOICES = {"plus": BOARD, "pico2": BOARD, "pico2w": PICO2W}
MARKERS = {BOOT: "INFO_UF2.TXT", DRIVE: "boot_out.txt"}
BOARD_NAMES = (BOOT, DRIVE, "RPI-RP2")      # drives that look like a board, ours or not
RASPBERRY_PI_VID = 0x2E8A                   # the USB maker number of the RP2350-Plus before boot.py names it
EVENT_MIXER_BYTES = 2048                    # 23 ms blocks: what the event firmware uses
SHOULDER_KEYS = ("key SHIFT", "key LIVE")
OLD_LOG_COLUMNS = ["box", "commit", "time", "result", "step", "note", "board_id", "serial"]
LOG_COLUMNS = OLD_LOG_COLUMNS + ["board", "uf2_sha256"]
T = TypeVar("T")


class Stop(Exception):
    """This box cannot go on. `what` went wrong, and `next_step` for the person."""

    def __init__(self, what: str, next_step: str) -> None:
        super().__init__(what)
        self.what, self.next_step = what, next_step


# ---------------------------------------------------------------- the release

class Manifest(NamedTuple):
    firmware: str
    sha256: str
    commit: str
    circuitpython: str
    board: str
    drive_folder: str
    drive_files: dict           # path on the drive -> sha256


class Release(NamedTuple):
    uf2: bytes
    manifest: Manifest
    files: dict                 # path on the drive -> bytes: the drive files and lib together
    lib_count: int


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_manifest(text: str) -> Manifest:
    """Read what release.sh wrote. Raises ValueError if a part is missing."""
    fields, files, folder, in_drive = {}, {}, "", False
    for line in text.splitlines():
        if line.startswith("  "):
            if in_drive:
                digest, _, path = line.strip().partition("  ")
                files[path] = digest
            continue
        drive = re.fullmatch(r"drive files \((.+)/\):", line)
        in_drive = bool(drive)
        if drive:
            folder = drive.group(1)
        else:
            name, _, value = line.partition(": ")
            fields[name] = value
    system = re.match(r"(\S+) at [^,]+(?:, board ([^,]+),)?", fields.get("circuitpython", ""))
    commit = fields.get("repo commit", "").split(" ")[0]
    if not (fields.get("firmware") and re.fullmatch(r"[0-9a-f]{64}", fields.get("sha256", "")) and system
            and (fields.get("board") or system.group(2))
            and re.fullmatch(r"[0-9a-f]{40}", commit) and folder and files):
        raise ValueError("the manifest is not complete")
    if fields.get("board") and system.group(2) and fields["board"] != system.group(2):
        raise ValueError("the manifest names two different boards")
    return Manifest(fields["firmware"], fields["sha256"], commit, system.group(1),
                    fields.get("board") or system.group(2), folder, files)


def release_problems(uf2_name: str, uf2: bytes, manifest: Manifest, drive_files: dict[str, bytes]) -> list[str]:
    """Everything that does not match between a release and its manifest."""
    problems = []
    if manifest.firmware != uf2_name:
        problems.append("the manifest is for %s, not %s" % (manifest.firmware, uf2_name))
    stem = "313box-%s-cp%s" % (manifest.commit[:12], manifest.circuitpython)
    if uf2_name not in (stem + ".uf2", stem + "-" + manifest.board + ".uf2"):
        problems.append("the firmware's name does not match the commit in the manifest")
    if manifest.board not in (BOARD, PICO2W):
        problems.append("the firmware is for the board %s, not a supported board" % manifest.board)
    if sha256(uf2) != manifest.sha256:
        problems.append("%s does not match the checksum in the manifest" % uf2_name)
    version = uf2_version(uf2)
    if version is None or not re.match(r"Adafruit CircuitPython %s(?:[- ]|$)" % re.escape(manifest.circuitpython), version):
        problems.append("the UF2 has no readable CircuitPython %s build identification" % manifest.circuitpython)
    if not {"boot.py", "code.py"} <= set(manifest.drive_files):
        problems.append("the manifest lists no boot.py or no code.py")
    for path, digest in sorted(manifest.drive_files.items()):
        if path not in drive_files:
            problems.append("the drive file %s is missing" % path)
        elif sha256(drive_files[path]) != digest:
            problems.append("the drive file %s does not match the manifest" % path)
    for path in sorted(set(drive_files) - set(manifest.drive_files)):
        problems.append("the drive file %s is not in the manifest" % path)
    return problems


def required_libraries(text: str) -> list[str]:
    lines = [line.split("#")[0].strip() for line in text.splitlines()]
    return [line for line in lines if line]


def lib_problems(lib_files: dict[str, bytes], required: list[str]) -> list[str]:
    """What is wrong with the saved lib folder. Paths are inside lib."""
    tops = {path.split("/")[0] for path in lib_files}
    problems = []
    if any(os.path.splitext(top)[0].lower() == "box" for top in tops):
        problems.append("the saved lib folder has `box` in it: delete that copy, the firmware has its own")
    have = {os.path.splitext(top)[0] for top in tops}
    problems += ["the saved lib folder has no %s" % name for name in required if name not in have]
    return problems


def safe_path(path: str) -> str:
    """A path the tool may write on the CIRCUITPY drive, or Stop. Never outside the drive, never the box code."""
    parts = path.split("/")
    folded = [part.lower() for part in parts]
    if (not path or "\\" in path or any(part in ("", ".", "..") for part in parts)
            or folded[:2] == ["lib", "box"] or os.path.splitext(folded[0])[0] == "box"):
        raise Stop("The release holds a file this tool will not copy: %r" % path, "Make the release again.")
    return path


def plan_files(drive_files: dict[str, bytes], lib_files: dict[str, bytes]) -> dict[str, bytes]:
    """Every file that goes on the CIRCUITPY drive, by its path there."""
    plan, paths = {}, {}
    for path, data in [*drive_files.items(), *(("lib/" + p, d) for p, d in lib_files.items())]:
        path = safe_path(path)
        parts = path.split("/")
        for length in range(1, len(parts) + 1):
            prefix = "/".join(parts[:length])
            key = prefix.casefold()
            is_file = length == len(parts)
            if key in paths and (paths[key] != (prefix, False) or is_file):
                raise Stop("Conflicting paths for %s on CIRCUITPY" % prefix, "Use the right release and lib folder.")
            paths[key] = (prefix, is_file)
        plan[path] = data
    return plan


def fail(problem: OSError) -> None:
    """For os.walk, which otherwise skips a folder it cannot list and says nothing."""
    raise problem


def read_tree(folder: str) -> dict[str, bytes]:
    """Every file under a folder, by its path inside it. Mac clutter is left out. Links are refused."""
    found = {}
    for here, folders, names in os.walk(folder, onerror=fail):
        folders[:] = sorted(name for name in folders if name != "__pycache__" and not name.startswith("._"))
        for name in folders + sorted(names):
            full = os.path.join(here, name)
            if os.path.islink(full):
                raise Stop("%s is a link, not a file" % full, "Use a plain copy of the folder.")
            if name in folders or name == ".DS_Store" or name.startswith("._"):
                continue
            with open(full, "rb") as f:
                found[os.path.relpath(full, folder).replace(os.sep, "/")] = f.read()
    return found


def release_board(text: str | None) -> str | None:
    found = re.search(r"^Board ID:\s*(\S+)\s*$", text or "", re.M)
    return found.group(1) if found else None


def pick_uf2(where: str, board: str | None) -> str:
    """Pick a board image, allowing the old single-image release."""
    if not os.path.isdir(where):
        return where
    names = sorted(n for n in os.listdir(where) if re.fullmatch(r"313box-.*\.uf2", n))
    if not names:
        raise Stop("No firmware file in %s" % where, "Give a release folder or its .uf2 file.")
    wanted = BOARD_CHOICES.get(board, board)
    choices = [n for n in names if n.endswith("-" + wanted + ".uf2")] if wanted else []
    if len(choices) == 1:
        return os.path.join(where, choices[0])
    if len(names) == 1:
        return os.path.join(where, names[0])
    raise Stop("Cannot choose a UF2 for %s" % (board or "this board"),
               "Use --board plus, pico2, or pico2w, or give the .uf2 file itself.")


def load_release(where: str, lib: str, board: str | None = None) -> Release:
    """Read a whole release into memory and check it. What is copied later is exactly what was checked here."""
    redo = "Download or build the release again, and do not flash any box with this one."
    where = pick_uf2(where, board)
    if not where.endswith(".uf2") or not os.path.isfile(where):
        raise Stop("No firmware file at %s" % where, "Give the release folder or its .uf2 file.")
    if not os.path.isdir(lib):
        raise Stop("No lib folder at %s" % lib, "Give the saved lib folder (docs/flashing.md, Before you start).")
    try:
        with open(where[:-len(".uf2")] + ".txt", encoding="utf-8") as f:
            manifest = parse_manifest(f.read())
    except (OSError, UnicodeDecodeError, ValueError) as problem:
        raise Stop("The manifest cannot be used: %s" % problem, redo) from problem
    with open(where, "rb") as f:
        uf2 = f.read()
    drive = read_tree(os.path.join(os.path.dirname(where), manifest.drive_folder))
    problems = release_problems(os.path.basename(where), uf2, manifest, drive)
    if problems:
        raise Stop("The release does not match its manifest:\n  " + "\n  ".join(problems), redo)
    if board and manifest.board != BOARD_CHOICES.get(board, board):
        raise Stop("The selected UF2 is for %s, not %s" % (manifest.board, board),
                   "Choose the right --board or release.")
    lib_files = read_tree(lib)
    with open(REQUIREMENTS, encoding="utf-8") as f:
        problems = lib_problems(lib_files, required_libraries(f.read()))
    if problems:
        raise Stop("\n  ".join(problems), "Fix the saved lib folder (docs/flashing.md, Before you start).")
    return Release(uf2, manifest, plan_files(drive, lib_files), len(lib_files))


# ---------------------------------------------------------------- what is plugged in

class Volume(NamedTuple):
    path: str
    name: str
    info_uf2: str | None        # the text of INFO_UF2.TXT, or None if there is none
    boot_out: str | None        # the text of boot_out.txt, or None
    mounted: bool               # a real mounted drive, not a left-over folder or a link
    usb: bool
    fat: bool
    device: str                 # disk4s1


class Port(NamedTuple):
    device: str
    product: str | None
    vid: int | None
    serial: str | None


def looks_like_a_board(volume: Volume) -> bool:
    return (volume.name.upper().startswith(BOARD_NAMES) or volume.info_uf2 is not None
            or volume.boot_out is not None)


def board_ports(ports: list[Port]) -> list[Port]:
    """One port for each board plugged in (a board may show more than one serial port)."""
    boards = {}
    for port in ports:
        if port.product == box_check.BOX_NAME or port.vid == RASPBERRY_PI_VID:
            boards.setdefault(port.serial or port.device, port)
    return list(boards.values())


def volume_problem(volume: Volume, kind: str) -> str | None:
    """Why this drive must not be written to as a `kind` drive (BOOT or DRIVE), or None if it is the right one."""
    text = volume.info_uf2 if kind == BOOT else volume.boot_out
    other = volume.boot_out if kind == BOOT else volume.info_uf2
    if volume.name != kind or os.path.basename(volume.path) != kind:
        return "its name is not %s" % kind
    if not volume.mounted:
        return "it is a left-over folder or a link, not a drive"
    if text is None:
        return "it has no %s" % MARKERS[kind]
    if other is not None:
        return "it has the marker files of both kinds of drive"
    if kind == BOOT and not re.search(r"^Board-ID:\s*RP2350\s*$", text, re.M):
        return "INFO_UF2.TXT is not from an RP2350"
    if kind == DRIVE and release_board(text) not in (BOARD, PICO2W):
        return "boot_out.txt is not from a supported RP2350 board"
    if not volume.usb:
        return "it is not a USB drive"
    if not volume.fat:
        return "it is not a FAT drive"
    return None


def board_uid(boot_out: str | None) -> str | None:
    found = re.search(r"^UID:\s*([0-9A-Fa-f]+)\s*$", boot_out or "", re.M)
    return found.group(1).upper() if found else None


def same_board(uid: str | None, serial: str | None) -> bool | None:
    """Whether a drive's UID and a port's USB serial number are one board. None if either is not known.
    CircuitPython prints both from the same chip number in the same order (main.c and usb_desc.c, 10.3.2)."""
    if not uid or not serial:
        return None
    return uid.upper() == serial.upper()


def only_one_box(volumes: list[Volume], ports: list[Port]) -> tuple[Volume | None, Port | None]:
    """The one drive and the one serial port of the one box plugged in. Stop if there is more than one box."""
    drives, boards = [v for v in volumes if looks_like_a_board(v)], board_ports(ports)
    # A boot drive has no serial port, so a port beside one belongs to another box.
    boot_and_port = bool(drives and boards and (drives[0].info_uf2 is not None
                                                or drives[0].name.upper().startswith((BOOT, "RPI-RP2"))))
    uid_mismatch = len(drives) == len(boards) == 1 and same_board(board_uid(drives[0].boot_out), boards[0].serial) is False
    if len(drives) > 1 or len(boards) > 1 or boot_and_port or uid_mismatch:
        seen = [v.path for v in drives] + ["%s (%s)" % (p.device, p.product) for p in boards]
        raise Stop("More than one board is plugged in: %s" % ", ".join(seen),
                   "Unplug every box but one. If only one is plugged in, unplug it, wait 5 seconds and plug it in.")
    return (drives[0] if drives else None), (boards[0] if boards else None)


def find_drive(volumes: list[Volume], ports: list[Port], kind: str) -> Volume | None:
    """The drive to write to, or None if it is not there yet. Stop if what is there must not be written to."""
    volume, _port = only_one_box(volumes, ports)
    if volume is None:
        return None
    elsewhere = DRIVE if kind == BOOT else BOOT
    if volume_problem(volume, elsewhere) is None:
        return None                         # the right board, showing its other drive
    problem = volume_problem(volume, kind)
    if problem:
        raise Stop("Not writing to %s: %s" % (volume.path, problem),
                   "Eject that drive, or plug in the right box, and run this again.")
    return volume


def uf2_version(uf2: bytes) -> str | None:
    """The line the firmware in a UF2 will write at the top of boot_out.txt, or None if it is not found."""
    if not uf2 or len(uf2) % 512:
        return None
    payloads = []
    for at in range(0, len(uf2), 512):
        block = uf2[at:at + 512]
        size = int.from_bytes(block[16:20], "little")
        if block[:8] != b"UF2\nWQ]\x9e" or block[-4:] != b"\x30\x6f\xb1\x0a" or not 0 < size <= 476:
            return None
        payloads.append(block[32:32 + size])
    found = re.search(rb"Adafruit CircuitPython [ -~]+ with [ -~]+", b"".join(payloads))
    return found.group().decode("ascii") if found else None


def boot_out_problem(text: str, release: Release) -> str | None:
    """Why the firmware that wrote boot_out.txt is not the one that was just copied, or None. A box that kept an
    older build, or stock CircuitPython, shows another version or build date here."""
    want, got = uf2_version(release.uf2), (text.splitlines() or [""])[0].strip()
    if want is None:
        return "the UF2 has no readable CircuitPython build identification"
    board = release_board(text)
    if board != release.manifest.board:
        return "the board is %s, but the copied UF2 is for %s" % (board or "unknown", release.manifest.board)
    return None if got == want else "the box runs %r, not %r" % (got, want)


def stray_code(paths: list[str], plan: dict[str, bytes]) -> list[str]:
    """Things on the drive that the release did not put there and that could change what the box runs. paths: every
    file and folder on the drive, folders ending in "/". Any .py or .mpy counts, in lib too: a library may try to
    import a module that is normally absent (typing). So do the other startup files (CircuitPython runs code.txt before
    code.py) and anything called `box` at the top. lib/box is left out: the tool removes it. Files that are not code
    change nothing and are left alone."""
    planned = {path.lower() for path in plan}
    found = set()
    for path in paths:
        low = path.lower().rstrip("/")
        parts = low.split("/")
        if low in planned or parts[:2] == ["lib", "box"] or any(part.startswith(".") for part in parts):
            continue
        code = not path.endswith("/") and low.endswith((".py", ".mpy"))
        starts = low == "settings.toml" or (low.split(".")[0] in ("code", "main", "boot", "safemode")
                                            and low.endswith(".txt"))
        if code or starts or os.path.splitext(parts[0])[0] == "box":
            found.add(path.rstrip("/"))
    return sorted(found)


def differences(plan: dict[str, bytes], found: dict[str, tuple[int, str] | None]) -> list[str]:
    """What is wrong with the files read back, as sentences. found: path -> (size, sha256), or None if missing."""
    wrong = []
    for path, data in sorted(plan.items()):
        got = found.get(path)
        if got is None:
            wrong.append("%s is missing" % path)
        elif got[0] != len(data):
            wrong.append("%s is %d bytes, not %d" % (path, got[0], len(data)))
        elif got[1] != sha256(data):
            wrong.append("%s has the right size and the wrong contents" % path)
    return wrong


# ---------------------------------------------------------------- the checks on the box

REBOOT_TO_BOOT_DRIVE = ("import microcontroller\n"
                        "microcontroller.on_next_reset(microcontroller.RunMode.UF2)\n"
                        "microcontroller.reset()\n")

# The same questions as "Check it worked" in docs/flashing.md, answered by the box itself.
FACTS = r'''
import sys, os, box
print("FACT", "version", os.uname().version)
print("FACT", "frozen", ".frozen" in sys.path)
print("FACT", "box", box.__file__)
from box.engine import Engine
_e = Engine()
print("FACT", "mixer", _e.hw.mixer_bytes)
print("FACT", "recoveries", hasattr(_e.hw.out, "dma_refill_recoveries"))
print("FACT", "serial", getattr(_e.hw, "serial", None))
'''
VERSION_FACTS = 'import os\nprint("FACT version", os.uname().version)\n'


def fact_problems(printed: str, circuitpython: str, serial: str | None = None) -> list[str]:
    """What the box's answers to FACTS say is wrong. serial: what the box must say its serial number is, if known."""
    facts = dict(re.findall(r"^FACT (\S+) (.*?)\s*$", printed, re.M))
    if not re.match(re.escape(circuitpython) + r"(?![0-9.])", facts.get("version", "")):
        return ["the box runs CircuitPython %r, not %s" % (facts.get("version"), circuitpython)]
    problems = []
    if facts.get("frozen") != "True" or facts.get("box") != "box/__init__.py":
        problems.append("the box is not using the box code inside the firmware (it uses %s)" % facts.get("box"))
    if facts.get("mixer") != str(EVENT_MIXER_BYTES):
        problems.append("the sound block is %s bytes, not %d" % (facts.get("mixer"), EVENT_MIXER_BYTES))
    if facts.get("recoveries") != "True":
        problems.append("the sound output did not start, or the firmware is not the event firmware")
    if serial and facts.get("serial") != serial:
        problems.append("the box says its serial number is %s, not %s" % (facts.get("serial"), serial))
    return problems


def hands_problems(printed: str, expected: list[str], shoulder_keys: bool) -> list[str]:
    """What failed in a box_check.py --hands run. Boxes with no SHIFT and LIVE keys fail those two, and only by
    "nothing happened": that is allowed unless shoulder_keys is True. Any other answer from them is a fault."""
    seen = {}
    for line in printed.splitlines():
        found = re.fullmatch(r"(PASS|FAIL)  (.+?)(?:   got (.*), wanted .*)?", line)
        if found:
            seen[found.group(2)] = (found.group(1), found.group(3))
    if sorted(seen) != sorted(expected):
        return ["the hands check did not finish"]
    problems = []
    for name in expected:
        verdict, got = seen[name]
        absent = name in SHOULDER_KEYS and not shoulder_keys and got == repr("nothing happened")
        if verdict != "PASS" and not absent:
            problems.append("%s: %s" % (name, got))
    return problems


# ---------------------------------------------------------------- the log

def box_number(text: str) -> int | None:
    """The number on the label, typed as 7 or as its serial 313-007."""
    text = text.strip()
    if re.fullmatch(r"313-[0-9]{3}", text):
        text = text[4:].lstrip("0")
    return int(text) if text.isascii() and text.isdecimal() and 1 <= int(text) <= 99 else None


def log_row(box: int, commit: str, when: datetime.datetime, failed: tuple[str, str] | None,
            board_id: str | None, serial: str | None = None, board: str = "", uf2_sha256: str = "",
            result: str | None = None) -> list[str]:
    step, note = failed or ("", "")
    return [str(box), commit[:12], when.isoformat(timespec="seconds"),
            result or ("FAIL" if failed else "PASS"), step, " ".join(note.split()),
            board_id or "", serial or "", board, uf2_sha256]


def already_passed(rows: list[dict[str, str]], box: int) -> bool:
    """Whether the newest row for this box is a PASS."""
    results = [row["result"] for row in rows if row["box"] == str(box)]
    return bool(results) and results[-1] == "PASS"


def other_number(rows: list[dict[str, str]], box: int, board_id: str | None) -> str | None:
    """The number this very board passed under, if it is not this one. A FAIL does not give a board its number: a
    mistyped number ends in a FAIL, and the right number must still work after it."""
    if not board_id:
        return None
    for row in reversed(rows):
        if row["board_id"] == board_id and row["result"] == "PASS":
            return row["box"] if row["box"] != str(box) else None
    return None


def serial_taken(rows: list[dict[str, str]], serial: str, board_id: str) -> str | None:
    """The other board that has, or may have, this serial burned in. Any row counts, a FAIL too: a burn is for good."""
    for row in rows:
        if row["serial"] == serial and row["board_id"] and row["board_id"] != board_id:
            return row["board_id"]
    return None


def other_serial(rows: list[dict[str, str]], serial: str, board_id: str) -> str | None:
    """Another serial this very board has, or may have part of. Two serials share rows, so a burn that was cut off must
    be finished with its own number: 313-007 could be burned over the first half of 313-008 without a clash."""
    for row in rows:
        if row["board_id"] == board_id and row["serial"] and row["serial"] != serial:
            return row["serial"]
    return None


def read_log(path: str) -> list[dict[str, str]]:
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return []
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f, restval="")
        if reader.fieldnames not in (OLD_LOG_COLUMNS, LOG_COLUMNS):
            raise Stop("%s is not a box log from this version of the tool" % path, "Give another file with --log.")
        return [{name: row.get(name, "") for name in LOG_COLUMNS} for row in reader]


def start_log(path: str) -> None:
    """Make sure the log can be written before any box is touched."""
    rows = read_log(path)
    try:
        if os.path.exists(path) and os.path.getsize(path):
            with open(path, newline="", encoding="utf-8") as f:
                old = csv.reader(f).__next__()
            if old == OLD_LOG_COLUMNS:
                rewrite_log(path, rows)
        with open(path, "a", newline="", encoding="utf-8") as f:
            if f.tell() == 0:
                csv.writer(f).writerow(LOG_COLUMNS)
    except OSError as problem:
        raise Stop("Cannot write the log %s: %s" % (path, problem), "Give another file with --log.") from problem


def add_row(path: str, row: list[str]) -> None:
    with open(path, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow(row)
        f.flush()
        os.fsync(f.fileno())


def rewrite_log(path: str, rows: list[dict[str, str]]) -> None:
    """Replace the CSV only after a complete new copy has been synced."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, temporary = tempfile.mkstemp(prefix=".box-log-", dir=folder, text=True)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=LOG_COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


LETTERS = {"P": ("####.", "#...#", "####.", "#....", "#...."), "A": (".###.", "#...#", "#####", "#...#", "#...#"),
           "S": (".####", "#....", ".###.", "....#", "####."), "F": ("#####", "#....", "####.", "#....", "#...."),
           "I": ("#####", "..#..", "..#..", "..#..", "#####"), "L": ("#....", "#....", "#....", "#....", "#####")}


def banner(word: str) -> str:
    """PASS or FAIL, large."""
    rows = ["  ".join(LETTERS[c][row] for c in word) for row in range(5)]
    return "\n".join("    " + row.replace(".", " ").replace("#", "█").rstrip() for row in rows)


# ---------------------------------------------------------------- the Mac: drives, serial, the person

def no_links(path: str, flags: int) -> int:
    """An opener that refuses a link. A FAT drive can hold links on a Mac, and one could lead off the drive."""
    return os.open(path, flags | os.O_NOFOLLOW, 0o666)


def list_drive(top: str) -> list[str]:
    """Every file and folder under `top`, by its path inside it, folders ending in "/". Links are not followed.
    An empty settings.toml is left out: CircuitPython puts one on every new board, and it sets nothing. So are folders
    whose name starts with a dot: nothing in them can be imported, and the Mac will not let anyone list .Trashes."""
    found = []
    for here, folders, names in os.walk(top, onerror=fail):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for name in folders + names:
            full = os.path.join(here, name)
            if name.startswith("."):
                continue
            info = os.lstat(full)
            if stat.S_ISLNK(info.st_mode):
                raise Stop("%s on CIRCUITPY is a link" % os.path.relpath(full, top),
                           "Put this box aside. Do not copy anything to it.")
            if here == top and name == "settings.toml" and info.st_size == 0:
                continue
            path = os.path.relpath(os.path.join(here, name), top).replace(os.sep, "/")
            found.append(path + "/" if name in folders else path)
    return found


class Mac:
    """Everything that touches hardware or the person. Tests use a stand-in."""

    def say(self, text: str = "") -> None:
        print(text, flush=True)

    def ask(self, question: str) -> str:
        return input(question + " ").strip()

    def yes(self, question: str) -> bool:
        while True:
            answer = self.ask(question + " (y/n)").lower()
            if answer in ("y", "yes", "n", "no"):
                return answer.startswith("y")

    def now(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def volumes(self) -> list[Volume]:
        """Every drive that could be a board. Only drives that look like one are asked about further."""
        found = []
        try:
            names = os.listdir("/Volumes")
        except OSError:
            return found
        for name in sorted(names):
            path = os.path.join("/Volumes", name)
            mounted = not os.path.islink(path) and os.path.ismount(path)
            if not mounted and not name.upper().startswith(BOARD_NAMES):
                continue
            if not mounted:
                found.append(Volume(path, name, None, None, False, False, False, ""))
                continue
            texts = {}
            for marker in MARKERS.values():
                try:
                    with open(os.path.join(path, marker), encoding="utf-8", errors="replace", opener=no_links) as f:
                        texts[marker] = f.read(4096)
                except OSError:
                    texts[marker] = None
            volume = Volume(path, name, texts[MARKERS[BOOT]], texts[MARKERS[DRIVE]],
                            mounted, False, False, "")
            if looks_like_a_board(volume):
                info = self.disk_info(path) if volume.mounted else {}
                found.append(volume._replace(usb=info.get("BusProtocol") == "USB",
                                             fat=info.get("FilesystemType") == "msdos",
                                             device=info.get("DeviceIdentifier", "")))
        return found

    def disk_info(self, path: str) -> dict:
        done = subprocess.run(["diskutil", "info", "-plist", path], capture_output=True, check=False)
        try:
            return plistlib.loads(done.stdout) if done.returncode == 0 else {}
        except plistlib.InvalidFileException:
            return {}

    def ports(self) -> list[Port]:
        from serial.tools import list_ports     # pyserial
        return [Port(p.device, p.product, p.vid, p.serial_number) for p in list_ports.comports()]

    def is_drive(self, volume: Volume) -> int | None:
        """The number the system gives a mounted drive, or None if nothing is mounted there with its marker file."""
        try:
            if not os.path.ismount(volume.path) or not os.path.isfile(os.path.join(volume.path, MARKERS[volume.name])):
                return None
            return os.stat(volume.path).st_dev
        except OSError:
            return None                         # it went away between one question and the next

    def write_file(self, path: str, data: bytes) -> None:
        """Plain bytes, no Finder attributes: those would put ._ files on the drive."""
        with open(path, "wb", opener=no_links) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())

    def write_firmware(self, path: str, data: bytes) -> None:
        """Write the UF2. The board restarts the moment it has the last block, so an error from the last piece or
        from closing the file is normal. Whether it worked shows in what the board does next."""
        f = open(path, "wb", buffering=0, opener=no_links)
        try:
            for at in range(0, len(data), 65536):
                piece = data[at:at + 65536]
                try:
                    if f.write(piece) != len(piece):
                        raise OSError("the drive took only part of the firmware")
                except OSError:
                    if at + len(piece) < len(data):
                        raise
            try:
                os.fsync(f.fileno())
            except OSError:
                pass
        finally:
            try:
                f.close()
            except OSError:
                pass

    def remount(self, volume: Volume) -> bool:
        """Unmount and mount the drive, so what is read next comes from the box and not from the Mac's memory."""
        for _ in range(5):
            if self.diskutil("unmount", volume.device):
                break
            self.sleep(2)
        else:
            return False
        return self.diskutil("mount", volume.device)

    def eject(self, volume: Volume) -> bool:
        return self.diskutil("eject", volume.device)

    def diskutil(self, verb: str, device: str) -> bool:
        return subprocess.run(["diskutil", verb, device], capture_output=True, check=False).returncode == 0

    def reboot_to_boot_drive(self, port: str) -> bool:
        import serial                           # pyserial
        try:
            with box_check.open_port(port) as box:
                if not box_check.raw_repl(box):
                    box_check.restart(box)
                    return False
                box.write(REBOOT_TO_BOOT_DRIVE.encode() + box_check.CTRL_D)
                box.flush()
        except (OSError, serial.SerialException):
            pass                                # the port goes away as the box restarts. The boot drive is the proof
        return True

    def has_picotool(self) -> bool:
        return shutil.which("picotool") is not None

    def picotool(self, *args: str) -> None:
        """Run picotool on the one board in boot mode. Never with -f or -F: those restart a running board."""
        done = subprocess.run(["picotool", *args], capture_output=True, text=True, check=False, timeout=60)
        if done.returncode != 0:
            said = " ".join((done.stderr + " " + done.stdout).split())
            raise OSError("picotool said: %s" % (said or "nothing"))

    def read_otp(self) -> bytes:
        """All of the one-time memory, raw. Changes nothing. A page that may not be read comes back as zeros."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "otp.bin")
            self.picotool("otp", "dump", "-r", "--output", path)
            with open(path, "rb") as f:
                return f.read()

    def burn_row(self, chip: str, row: int, value: int) -> None:
        """Write one row of the one-time memory of this chip, for good. picotool exits with 0 even if its own check of
        the row fails, so the caller reads everything back."""
        if row not in box_serial.BURN_ROWS or not 0 < value <= 0xFFFF:
            raise ValueError("row 0x%03x is not a row this tool may burn" % row)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "row.bin")
            with open(path, "wb") as f:
                f.write(value.to_bytes(2, "little"))
            self.picotool("otp", "load", "-e", "-s", "0x%03x" % row, path, "-t", "bin", "--ser", chip)

    def facts(self, port: str) -> str:
        import serial                           # pyserial
        try:
            with box_check.open_port(port) as box:
                return box_check.check(box, FACTS, seconds=30, runner='\nprint("DONE 1")\n')
        except (OSError, serial.SerialException, SystemExit) as problem:
            return "no answer: %s" % problem

    def version(self, port: str) -> str:
        """Read only the firmware version, safe on a Pico without box hardware."""
        import serial
        try:
            with box_check.open_port(port) as box:
                return box_check.check(box, VERSION_FACTS, seconds=30, runner='\nprint("DONE 1")\n')
        except (OSError, serial.SerialException, SystemExit) as problem:
            return "no answer: %s" % problem

    def run_check(self, port: str, hands: bool) -> tuple[int, str]:
        """Run box_check.py, showing its lines as they come. Returns (exit code, everything it printed)."""
        command = [sys.executable, "-u", os.path.join(HERE, "box_check.py")] + (["--hands"] if hands else []) + [port]
        lines = []
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as run:
            try:
                for line in run.stdout:
                    print("    " + line, end="", flush=True)
                    lines.append(line)
            except KeyboardInterrupt:
                run.wait()                      # it got the Ctrl-C too, and restarts the box on its way out
                raise
        return run.returncode, "".join(lines)


# ---------------------------------------------------------------- one box, from start to finish

def wait_for(mac: Mac, look: Callable[[], T | None], seconds: float, settle: float = 6) -> T | None:
    """Call look() until it returns something, or None when the time is up. A Stop from look() counts only once it
    has lasted `settle` seconds: while a box restarts, its old drive and its new one can both show for a moment."""
    start, stopped_at = mac.now(), None
    while True:
        try:
            found = look()
            stopped_at = None
            if found:
                return found
        except Stop:
            stopped_at = mac.now() if stopped_at is None else stopped_at
            if mac.now() - stopped_at >= settle:
                raise
        if mac.now() - start >= seconds:
            return None
        mac.sleep(0.5)


def guarded(mac: Mac, volume: Volume, kind: str, number: int | None, path: str = "") -> str:
    """The full path of something on the drive, checked again just before it is touched: still the drive that was
    found, still mounted, still with its marker file, and no link on the way that could lead off the drive."""
    current = find_drive(mac.volumes(), mac.ports(), kind)
    if current != volume or number is None or mac.is_drive(volume) != number:
        raise Stop("The %s drive went away or changed while it was in use" % kind,
                   "Unplug the box, plug it in again, and start this box over.")
    full = volume.path
    for part in path.split("/") if path else []:
        full = os.path.join(full, part)
        try:
            there = os.lstat(full)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(there.st_mode) or there.st_dev != number:
            raise Stop("%s on the %s drive is a link, or leads off the drive" % (path, kind),
                       "Put this box aside. Do not copy anything to it.")
    return full


def open_boot_drive(mac: Mac, box: int) -> tuple[Volume, str | None]:
    look = lambda: find_drive(mac.volumes(), mac.ports(), BOOT)  # noqa: E731
    volume = look()
    if volume:
        return volume, None
    _drive, port = only_one_box(mac.volumes(), mac.ports())
    serial = port.serial if port else None
    if port and mac.yes("A box is running on %s. Is it box %d, and may I restart it and replace its firmware and files?"
                        % (port.device, box)):
        _drive, confirmed = only_one_box(mac.volumes(), mac.ports())
        if confirmed != port:
            raise Stop("The box changed while waiting for confirmation", "Plug in the intended box and start over.")
        if mac.reboot_to_boot_drive(port.device):
            volume = wait_for(mac, look, 20)
        if volume:
            return volume, serial
        mac.say("It did not open its boot drive. Use the button instead.")
    mac.say("Unplug the box. Hold the BOOT button on the board, plug in USB-C, and let go when you see RP2350.")
    mac.say("Waiting for the RP2350 drive (5 minutes)...")
    volume = wait_for(mac, look, 300)
    if not volume:
        raise Stop("No RP2350 drive", "Try another USB cable (some only charge), then hold BOOT while plugging in.")
    return volume, serial


def read_board(mac: Mac) -> tuple[bytes, str]:
    """(the one-time memory, the chip's own number) of the one board in boot mode."""
    try:
        dump = mac.read_otp()
        return dump, box_serial.chip_id(dump)
    except (OSError, subprocess.TimeoutExpired, box_serial.Wrong) as problem:
        raise Stop("The chip's one-time memory could not be read: %s" % problem,
                   "Hold BOOT while plugging in, and start this box over. Nothing was burned.") from problem


def check_board(rows: list[dict[str, str]], box: int, serial: str, dump: bytes, chip: str,
                port_serial: str | None) -> list[tuple[int, int]]:
    """The rows to burn so this board has this serial. Stop if it is not the board, or the serial, it should be."""
    if same_board(chip, port_serial) is False:
        raise Stop("A different box is in boot mode", "Start over with the box you were working on. Nothing was burned.")
    before = other_number(rows, box, chip)
    if before:
        raise Stop("This board is already box %s in the log" % before,
                   "Use number %s for it, or fix the log by hand if that is wrong." % before)
    taken = serial_taken(rows, serial, chip)
    if taken:
        raise Stop("%s is already burned into another board (%s)" % (serial, taken), "Use another number for this box.")
    held = box_serial.held(dump) or other_serial(rows, serial, chip)
    if held and held != serial:
        raise Stop("This board is %s for good" % held, "Use number %d for it." % int(held[4:]))
    try:
        return box_serial.missing(dump, serial)
    except box_serial.Wrong as problem:
        raise Stop(str(problem), "Put this box aside. Nothing was burned.") from problem


def burn_serial(mac: Mac, box: int, serial: str, chip: str, claim: Callable[[], None]) -> None:
    """Burn the missing rows, after the person has typed the number again, and prove it. claim() is called before the
    first burn and puts a row in the log: from then on the number may be in this chip, even if this program is killed."""
    mac.say()
    mac.say("BURNING %s INTO THIS CHIP. THIS CANNOT BE UNDONE. Check the number on the label." % serial)
    if mac.ask("Type the box number again to burn it, or just Enter to stop:") != str(box):
        raise Stop("The serial number was not confirmed", "Start this box over. Nothing was burned.")
    dump, now_in = read_board(mac)
    if now_in != chip:
        raise Stop("The box changed while waiting for you", "Start over with the box you were working on. Nothing was burned.")
    try:
        to_burn = box_serial.missing(dump, serial)
    except box_serial.Wrong as problem:
        raise Stop(str(problem), "Put this box aside. Nothing was burned.") from problem
    try:
        claim()
    except OSError as problem:
        raise Stop("The log could not be written: %s" % problem, "Fix that first. Nothing was burned.") from problem
    mac.say("Burning. Do not touch the cable.")
    trouble = ""
    try:
        for row, value in to_burn:
            mac.burn_row(chip, row, value)
    except (OSError, subprocess.TimeoutExpired) as problem:
        trouble = str(problem)
    dump, now_in = read_board(mac)
    try:
        done = now_in == chip and not box_serial.missing(dump, serial) and box_serial.held(dump) == serial
    except box_serial.Wrong as problem:
        raise Stop("The serial number did not burn right: %s" % problem, "Put this box aside.") from problem
    if not done:
        raise Stop("The serial number is not all burned. %s" % trouble, "Start this box over: it burns what is missing.")


def copy_firmware(mac: Mac, release: Release, volume: Volume) -> None:
    number = mac.is_drive(volume)
    mac.say("Copying the firmware. Do not touch the cable.")
    try:
        mac.write_firmware(guarded(mac, volume, BOOT, number, release.manifest.firmware), release.uf2)
    except OSError as problem:
        raise Stop("The firmware copy stopped: %s" % problem,
                   "Hold BOOT while plugging in, and start this box over.") from problem
    if not wait_for(mac, lambda: mac.is_drive(volume) != number, 60):
        raise Stop("The box did not take the firmware: RP2350 is still there",
                   "Unplug, hold BOOT while plugging in, and start this box over.")


def open_circuitpy(mac: Mac, bare: bool = False) -> Volume:
    """Wait for CIRCUITPY. A box that had our boot.py already starts with it hidden, and says so by its serial port."""
    mac.say("Waiting for the box to restart...")

    def look() -> tuple[Volume | None] | None:
        volume = find_drive(mac.volumes(), mac.ports(), DRIVE)
        hidden = [p for p in board_ports(mac.ports()) if p.product == box_check.BOX_NAME]
        return (volume,) if volume else (None,) if hidden else None
    seen = wait_for(mac, look, 60)
    if seen and seen[0] is None:
        mac.sleep(5)                        # the serial port can show a moment before the drive
        seen = wait_for(mac, look, 10)
    if seen and seen[0]:
        return seen[0]
    if bare:
        raise Stop("CIRCUITPY is hidden on this bare Pico",
                   "Set it aside for the fix-it desk. Use CircuitPython safe mode to expose the drive and save its files.")
    mac.say("CIRCUITPY is hidden. Unplug the box, hold MUTE, plug it in, and let go when you see CIRCUITPY.")
    mac.say("Waiting for the CIRCUITPY drive (5 minutes)...")
    volume = wait_for(mac, lambda: find_drive(mac.volumes(), mac.ports(), DRIVE), 300)
    if not volume:
        raise Stop("No CIRCUITPY drive", "Check the MUTE key is soldered, then start this box over.")
    return volume


def copy_files(mac: Mac, volume: Volume, plan: dict[str, bytes], keep: str | None = None) -> None:
    """Back up unknown drive files before replacing the release. Never discard recordings."""
    number = mac.is_drive(volume)
    top = guarded(mac, volume, DRIVE, number)
    try:
        stray = find_unknown_files(top, plan)
        if stray and keep and mac.yes("CIRCUITPY has files that are not from this release: %s. Move it to %s on this "
                                      "Mac and go on?" % (", ".join(stray), keep)):
            move_off(mac, volume, number, stray, keep)
        if stray:
            remaining = find_unknown_files(top, plan)
            if remaining:
                raise Stop("CIRCUITPY has files that are not from this release: %s" % ", ".join(remaining),
                           "Start over and say yes to backing them up, or move them off the drive by hand.")
        remove_lib_box(mac, volume, number)
        for path, data in sorted(plan.items(), key=lambda item: (item[0] == "code.py", item[0])):
            target = guarded(mac, volume, DRIVE, number, safe_path(path))
            if on_drive(target) == (len(data), sha256(data)):
                continue                    # already right: a rerun writes only what is not
            os.makedirs(os.path.dirname(target), exist_ok=True)
            mac.write_file(target, data)
    except OSError as problem:
        raise Stop("Copying to CIRCUITPY stopped: %s" % problem,
                   "Unplug, hold MUTE while plugging in, and start this box over.") from problem


def find_stray_code(top: str, plan: dict[str, bytes]) -> list[str]:
    try:
        return stray_code(list_drive(top), plan)
    except OSError as problem:
        raise Stop("Could not read all of CIRCUITPY: %s" % problem,
                   "Unplug, hold MUTE while plugging in, and start this box over.") from problem


def find_unknown_files(top: str, plan: dict[str, bytes]) -> list[str]:
    try:
        paths = list_drive(top)
    except OSError as problem:
        raise Stop("Could not read all of CIRCUITPY: %s" % problem,
                   "Unplug, hold MUTE while plugging in, and start this box over.") from problem
    planned = {path.lower() for path in plan}
    folders = {part.lower() for path in plan for part in
               ("/".join(path.split("/")[:n]) for n in range(1, len(path.split("/"))))}
    unknown = []
    for path in paths:
        clean = path.rstrip("/")
        low = clean.lower()
        if low == "boot_out.txt" or low == "lib/box" or low.startswith("lib/box/"):
            continue
        if low in planned or (path.endswith("/") and low in folders):
            continue
        if not any(clean.startswith(parent + "/") for parent in unknown):
            unknown.append(clean)
    return unknown


def move_off(mac: Mac, volume: Volume, number: int | None, stray: list[str], keep: str) -> None:
    """Copy each stray file or folder to keep, check every copy byte for byte, and only then remove it from the drive.
    A name that is already in keep stops the box: nothing is overwritten on this Mac. A file inside a stray folder goes
    with the folder."""
    stray = [path for path in stray if not any(path.startswith(other + "/") for other in stray)]
    for path in stray:
        if path.startswith("/") or not path or {"", ".", ".."} & set(path.split("/")):
            raise Stop("A strange name on CIRCUITPY: %r" % path, "Put this box aside.")
        source = guarded(mac, volume, DRIVE, number, path)
        target = os.path.join(keep, *path.split("/"))
        if os.path.lexists(target):
            raise Stop("%s is already in %s" % (path, keep), "Move it away there, and start this box over.")
        is_dir = os.path.isdir(source)
        if is_dir:
            files = read_tree(source)
        else:
            with open(source, "rb", opener=no_links) as f:
                files = {"": f.read()}
        for inside, data in files.items():
            copy = os.path.join(target, inside) if inside else target
            os.makedirs(os.path.dirname(copy), exist_ok=True)
            with open(copy, "xb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
        if is_dir:
            os.makedirs(target, exist_ok=True)
            copied = read_tree(target)
        else:
            with open(target, "rb") as f:
                copied = {"": f.read()}
        if copied != files:
            raise Stop("The copy of %s on this Mac does not match the drive" % path, "Start this box over.")
        source = guarded(mac, volume, DRIVE, number, path)
        if is_dir:
            current = read_tree(source)
        else:
            with open(source, "rb", opener=no_links) as f:
                current = {"": f.read()}
        if current != files:
            raise Stop("%s changed on CIRCUITPY during the copy" % path, "Start this box over.")
        if is_dir:
            shutil.rmtree(source)
        else:
            os.unlink(source)
        mac.say("Moved %s to %s" % (path, target))


def stop_on_stray_code(top: str, plan: dict[str, bytes]) -> None:
    stray = find_stray_code(top, plan)
    if stray:
        raise Stop("CIRCUITPY has code that is not from this release: %s" % ", ".join(stray),
                   "Start this box over and say yes to moving it, or move it off the drive by hand.")


def remove_lib_box(mac: Mac, volume: Volume, number: int | None) -> None:
    """The one thing this tool deletes: lib/box on the CIRCUITPY drive."""
    old = guarded(mac, volume, DRIVE, number, "lib/box")
    if os.path.isdir(old) and not os.path.islink(old):
        mac.say("Removing lib/box from the drive. The firmware has its own copy.")
        shutil.rmtree(old)
    elif os.path.lexists(old):
        os.unlink(old)


def on_drive(path: str) -> tuple[int, str] | None:
    """(size, sha256) of a file on the drive, or None if it is not there or will not be read."""
    try:
        with open(path, "rb", opener=no_links) as f:
            data = f.read()
    except OSError:
        return None
    return len(data), sha256(data)


def verify_files(mac: Mac, volume: Volume, plan: dict[str, bytes]) -> Volume:
    """Read every file back from the box. Returns the drive, which has been mounted again."""
    again = "Unplug, hold MUTE while plugging in, and start this box over."
    guarded(mac, volume, DRIVE, mac.is_drive(volume))
    if not mac.remount(volume):
        raise Stop("The Mac would not unmount and mount CIRCUITPY to read it back",
                   "Close Finder windows on it. " + again)
    remounted = wait_for(mac, lambda: find_drive(mac.volumes(), mac.ports(), DRIVE), 20)
    if not remounted:
        raise Stop("CIRCUITPY did not come back", again)
    if same_board(board_uid(volume.boot_out), board_uid(remounted.boot_out)) is not True:
        raise Stop("A different box was mounted for file verification", again)
    volume = remounted
    number = mac.is_drive(volume)
    stop_on_stray_code(guarded(mac, volume, DRIVE, number), plan)
    found = {path: on_drive(guarded(mac, volume, DRIVE, number, path)) for path in plan}
    wrong = differences(plan, found)
    if os.path.lexists(guarded(mac, volume, DRIVE, number, "lib/box")):
        wrong.append("lib/box is still on the drive")
    if wrong:
        raise Stop("Files on the box are wrong: %s" % "; ".join(wrong), again)
    return volume


def replug(mac: Mac, volume: Volume) -> Port:
    """Ask for an unplug and a replug, see both happen, and return the running box's port."""
    guarded(mac, volume, DRIVE, mac.is_drive(volume))
    if not mac.eject(volume):
        mac.say("Eject CIRCUITPY in Finder first.")
    mac.say("Unplug the box. Count to three. Plug it in again without touching any key.")

    def gone() -> bool:
        return not board_ports(mac.ports()) and not any(looks_like_a_board(v) for v in mac.volumes())
    if not wait_for(mac, gone, 300):
        raise Stop("The box was not unplugged", "Start this box over.")

    def back() -> Port | None:
        drive, port = only_one_box(mac.volumes(), mac.ports())
        if drive:
            raise Stop("%s is showing: the box did not start the normal way" % drive.path,
                       "If you held MUTE or BOOT, start this box over without. Otherwise boot.py did not run.")
        return port if port and port.product == box_check.BOX_NAME else None
    port = wait_for(mac, back, 120)
    if not port:
        raise Stop("No 313 Box came back on USB", "Check the cable, then start this box over.")
    mac.sleep(8)                            # the boot animation
    return port


def running_box(mac: Mac, port: Port) -> Port:
    """The same box again. Checks restart it, so look it up each time."""
    def look() -> Port | None:
        _drive, found = only_one_box(mac.volumes(), mac.ports())
        return found if found and found.product == box_check.BOX_NAME else None
    found = wait_for(mac, look, 30)
    if not found or same_board(port.serial, found.serial) is not True:
        raise Stop("The box that was being checked is gone", "Plug it in and start this box over.")
    return found


def check_box(mac: Mac, release: Release, port: Port, mark: Callable[[str], None], shoulder_keys: bool,
              serial: str | None) -> None:
    mark("firmware check")
    check_version(mac, release, port, serial)
    mark("engine check")
    mac.sleep(8)
    port = running_box(mac, port)
    code, _printed = mac.run_check(port.device, False)
    if code != 0:
        raise Stop("box_check.py failed", "Read the FAIL lines above, then start this box over or put it aside.")
    mark("hands check")
    mac.say()
    mac.say("Now your hands: 16 pads, 6 keys, 3 knobs. Do what each line says.")
    if not shoulder_keys:
        mac.say("It also asks for SHIFT and LIVE. If the box has no such keys, press nothing and wait 15 seconds each.")
    mac.ask("Press Enter when you are ready.")
    port = running_box(mac, port)
    code, printed = mac.run_check(port.device, True)
    problems = hands_problems(printed, box_hands_steps.expected(), shoulder_keys)
    if problems or code not in (0, 1):
        raise Stop("; ".join(problems) or "the hands check crashed",
                   "Check the solder on what failed, then start this box over.")
    mac.sleep(8)
    running_box(mac, port)
    mark("screen")
    if not mac.yes("Screen: is the pad grid whole and easy to read?"):
        raise Stop("The screen is not right", "Check the screen's four wires, then start this box over.")
    mark("headphones")
    mac.say("Plug in headphones and press a few pads. Press PLAY to start a beat, and again to stop.")
    if not mac.yes("Headphones: clean sound in both ears?"):
        raise Stop("The sound is not right", "Check the sound board's wires and the plug, then start this box over.")


def check_version(mac: Mac, release: Release, port: Port, serial: str | None) -> None:
    port = running_box(mac, port)
    mac.say("Asking the box what it is running...")
    problems = fact_problems(mac.facts(port.device), release.manifest.circuitpython, serial)
    if problems:
        raise Stop("; ".join(problems), "Start this box over. If it fails again, put it aside.")


def do_box(mac: Mac, release: Release, box: int, rows: list[dict[str, str]], shoulder_keys: bool,
           now: Callable[[], datetime.datetime], record: Callable[[list[str]], None] | None,
           keep: str | None = None, bare: bool = False) -> list[str]:
    """Take one box from start to finish. Returns its row for the log. record writes a row in the log at once, for the
    moment before a burn; None is --no-serial. keep: where stray code on the drive may be moved, after a yes."""
    at, board_id, failed, next_step = ["start"], None, None, ""
    burned = None                               # the serial the chip holds, or may hold after a burn that went wrong

    def mark(step: str) -> None:
        at[0] = step

    def claim() -> None:
        nonlocal burned
        row = log_row(box, release.manifest.commit, now(), ("serial number", "burning"), board_id,
                      box_serial.serialno.name(box), release.manifest.board, release.manifest.sha256)
        row[3] = "BURNING"
        record(row)
        burned = box_serial.serialno.name(box)
    try:
        mark("boot drive")
        drive, _port = only_one_box(mac.volumes(), mac.ports())
        seen = release_board(drive.boot_out) if drive else None
        if seen and seen != release.manifest.board:
            raise Stop("This board is %s, but the UF2 is for %s" % (seen, release.manifest.board),
                       "Choose the matching --board and release before flashing.")
        boot, serial = open_boot_drive(mac, box)
        before = other_number(rows, box, serial.upper() if serial else None)
        if before:
            raise Stop("This board is already box %s in the log" % before,
                       "Use number %s for it, or fix the log by hand if that is wrong." % before)
        if record:
            mark("serial number")
            wanted = box_serial.serialno.name(box)
            dump, chip = read_board(mac)
            board_id, burned = chip, box_serial.held(dump)
            if check_board(rows, box, wanted, dump, chip, serial):
                burn_serial(mac, box, wanted, chip, claim)
            burned, serial = wanted, chip       # from here on, only this chip will do
            mac.say("This chip is %s." % burned)
            boot = wait_for(mac, lambda: find_drive(mac.volumes(), mac.ports(), BOOT), 20)
            if not boot:
                raise Stop("The RP2350 drive went away", "Hold BOOT while plugging in, and start this box over.")
        mark("firmware")
        copy_firmware(mac, release, boot)
        mark("CIRCUITPY drive")
        volume = open_circuitpy(mac, bare)
        uid = board_uid(volume.boot_out)
        if not uid:
            raise Stop("CIRCUITPY did not report a chip number", "Start this box over. If it happens again, put the box aside.")
        if serial and not same_board(uid, serial):
            raise Stop("A different box came back after flashing", "Start over with the box you were working on.")
        board_id = uid
        problem = boot_out_problem(volume.boot_out or "", release)
        if problem:
            raise Stop(problem, "Start this box over. The firmware did not take.")
        before = other_number(rows, box, board_id)
        if before:
            raise Stop("This board is already box %s in the log" % before,
                       "Use number %s for it, or fix the log by hand if that is wrong." % before)
        mark("copy files")
        mac.say("Copying %d files..." % len(release.files))
        copy_files(mac, volume, release.files, keep)
        mark("check files")
        mac.say("Reading them back...")
        volume = verify_files(mac, volume, release.files)
        mac.say("All %d files are right." % len(release.files))
        if bare:
            mark("firmware check")
            ports = board_ports(mac.ports())
            if len(ports) != 1 or same_board(board_id, ports[0].serial) is not True:
                raise Stop("No matching serial port for this Pico", "Check the USB cable and start over.")
            answer = mac.version(ports[0].device)
            version = re.search(r"^FACT version (.*)$", answer, re.M)
            if not version or not re.match(re.escape(release.manifest.circuitpython) + r"(?![0-9.])",
                                            version.group(1)):
                raise Stop("The Pico did not report CircuitPython %s over serial" % release.manifest.circuitpython,
                           "Hold BOOTSEL while plugging it in, then re-flash.")
            mac.say("FLASHED-UNCHECKED. Fit this Pico to its PCB, then run --check-only.")
            mac.say("To re-flash a bare Pico, hold BOOTSEL while plugging it in.")
            return log_row(box, release.manifest.commit, now(), None, board_id, burned,
                           release.manifest.board, release.manifest.sha256, "FLASHED-UNCHECKED")
        mark("replug")
        port = replug(mac, volume)
        if same_board(board_id, port.serial) is not True:
            raise Stop("A different box was plugged in", "Start over with the box you were working on.")
        check_box(mac, release, port, mark, shoulder_keys, burned)
    except Stop as stop:
        failed, next_step = (at[0], stop.what), stop.next_step
    except KeyboardInterrupt:
        failed, next_step = (at[0], "stopped by you"), "Start this box over when you are ready."
    except Exception as problem:            # anything unforeseen is a FAIL with a row, never a lost box
        failed = (at[0], "%s: %s" % (type(problem).__name__, problem))
        next_step = "Start this box over. If it happens again, put the box aside."
    if bare and next_step and "BOOTSEL" not in next_step and "safe mode" not in next_step:
        next_step += " Hold BOOTSEL while plugging it in to re-flash."
    report(mac, box, failed, next_step)
    return log_row(box, release.manifest.commit, now(), failed, board_id, burned,
                   release.manifest.board, release.manifest.sha256)


def report(mac: Mac, box: int, failed: tuple[str, str] | None, next_step: str) -> None:
    mac.say()
    mac.say("=" * 64)
    mac.say(banner("FAIL" if failed else "PASS"))
    mac.say()
    if failed:
        mac.say("    BOX %d FAILED at: %s" % (box, failed[0]))
        mac.say("    What happened: %s" % failed[1])
        mac.say("    NEXT: %s" % next_step)
    else:
        mac.say("    BOX %d IS GOOD." % box)
        mac.say("    NEXT: unplug it, put label %d on it, and take the next box." % box)
    mac.say("=" * 64)


def check_only(mac: Mac, release: Release, box: int, rows: list[dict[str, str]],
               shoulder_keys: bool, when: datetime.datetime) -> tuple[int, list[dict[str, str]]]:
    """Check a fitted PCB and replace its matching FLASHED-UNCHECKED log row."""
    drive, port = only_one_box(mac.volumes(), mac.ports())
    if not port or not port.serial or port.product != box_check.BOX_NAME:
        raise Stop("No running 313 Box serial port", "Plug in the fitted box and run --check-only again.")
    if drive and release_board(drive.boot_out) != release.manifest.board:
        raise Stop("The board does not match the selected UF2", "Choose the right --board.")
    matches = [i for i, row in enumerate(rows) if row["box"] == str(box) and
               row["board_id"].upper() == port.serial.upper() and row["result"] == "FLASHED-UNCHECKED"]
    if not matches:
        raise Stop("No FLASHED-UNCHECKED row for this box and chip", "Use the box number and log from the flash run.")
    index = matches[-1]
    row = rows[index]
    if ((row["board"] and row["board"] != release.manifest.board) or
            (row["uf2_sha256"] and row["uf2_sha256"] != release.manifest.sha256)):
        raise Stop("The release does not match this box's flash log", "Use the release that was flashed onto it.")
    at, failed, next_step = ["firmware check"], None, ""
    try:
        check_box(mac, release, port, lambda step: at.__setitem__(0, step), shoulder_keys, row["serial"] or None)
    except Stop as stop:
        failed, next_step = (at[0], stop.what), stop.next_step
    except (KeyboardInterrupt, Exception) as problem:
        failed, next_step = (at[0], str(problem)), "Fix this box, then run --check-only again."
    report(mac, box, failed, next_step)
    status = "FLASHED-UNCHECKED" if failed else "PASS"
    row.update(zip(LOG_COLUMNS, log_row(box, release.manifest.commit, when, failed, port.serial,
                                        row["serial"], release.manifest.board, release.manifest.sha256, status)))
    return (1 if failed else 0), rows


# ---------------------------------------------------------------- the command

def describe_release(release: Release) -> str:
    m = release.manifest
    return ("Release %s, CircuitPython %s. The firmware matches its manifest (sha256 %s...).\n"
            "%d drive files match the manifest, and %d library files. %d KB in all for CIRCUITPY."
            % (m.commit[:12], m.circuitpython, m.sha256[:12], len(m.drive_files), release.lib_count,
               sum(map(len, release.files.values())) // 1024))


def dry_run(mac: Mac, release: Release, log: str, rows: list[dict[str, str]], with_serial: bool,
            bare: bool = False, check_only_mode: bool = False) -> int:
    """Say what is plugged in and what each step would do. Reads drives' names and marker files, writes nothing,
    and opens no serial port."""
    mac.say("DRY RUN: nothing is written, and no box is restarted.")
    mac.say(describe_release(release))
    mac.say("Board image: %s" % release.manifest.board)
    mac.say()
    try:
        ports = mac.ports()
    except ImportError:
        ports = []
        mac.say("pyserial is not installed, so serial ports were not looked at (pip install pyserial).")
    volumes = mac.volumes()
    mac.say("Plugged in now:")
    for volume in volumes:
        kind = BOOT if volume.info_uf2 is not None or volume.name.upper().startswith(BOOT) else DRIVE
        mac.say("  drive %s: %s" % (volume.path, volume_problem(volume, kind) or "could be written to"))
    for port in board_ports(ports):
        mac.say("  box on %s (%s)" % (port.device, port.product))
    if not volumes and not board_ports(ports):
        mac.say("  no box")
    ready = True
    try:
        only_one_box(volumes, ports)
    except Stop as stop:
        ready = False
        mac.say("  WOULD REFUSE: %s" % stop.what)
        mac.say("  NEXT: %s" % stop.next_step)
    mac.say()
    mac.say("For each box it would:")
    if check_only_mode:
        steps = ["find the fitted box and its FLASHED-UNCHECKED row in %s" % log,
                 "check the firmware version over serial and run box_check.py",
                 "run box_check.py --hands, then ask about the screen and headphones",
                 "record the check in that serial's row, keeping it unchecked if a check fails"]
    else:
        steps = ["ask for the box number, and add a row to %s (%d rows now)" % (log, len(rows)),
             "find the RP2350 drive: restart a running box into it, or ask for BOOT + plug in",
             "burn the serial number (313-001 for box 1) into the chip for good, if it has none" if with_serial
             else "leave the chip's serial number alone (--no-serial)",
             "copy %s (%d KB) to RP2350 and wait for the restart" % (release.manifest.firmware,
                                                                   len(release.uf2) // 1024),
             "wait for CIRCUITPY and check that its board matches the copied UF2",
             "back up unknown drive files, including sounds, before removing them",
             "remove lib/box from CIRCUITPY if it is there",
             "copy %d files to CIRCUITPY and read each back by size and sha256" % len(release.files),
             *( ["check the firmware version over serial and log FLASHED-UNCHECKED; stop before PCB tests"] if bare else
                ["eject, ask for an unplug and a replug, and see both",
                 "ask the box what firmware it runs, then run box_check.py",
                 "run box_check.py --hands, then ask about the screen and the headphones",
                 "print PASS or FAIL with the next step"])]
    for n, step in enumerate(steps, 1):
        mac.say("  %2d. %s" % (n, step))
    mac.say()
    mac.say("Files for CIRCUITPY:")
    for path, data in sorted(release.files.items()):
        mac.say("  %8d  %s  %s" % (len(data), sha256(data)[:12], path))
    return 0 if ready else 1


def moved_off_folder(log: str, box: int, when: datetime.datetime) -> str:
    """Where stray code from one box goes: beside the log, one folder per box and run."""
    return os.path.join(os.path.dirname(os.path.abspath(log)), "moved-off", "box-%d-%s" % (box, when.strftime("%Y%m%d-%H%M%S")))


def default_log(release_path: str) -> str:
    folder = release_path if os.path.isdir(release_path) else os.path.dirname(os.path.abspath(release_path))
    return os.path.join(folder, "box-log.csv")


def main(argv: list[str] | None = None, mac: Mac | None = None) -> int:
    parser = argparse.ArgumentParser(description="Flash and check 313 Boxes, one at a time. See docs/flashing.md.")
    parser.add_argument("release", help="the release folder, or the .uf2 file in it")
    parser.add_argument("lib", help="the saved lib folder")
    parser.add_argument("--log", help="the CSV file (default: box-log.csv beside the release)")
    parser.add_argument("--shoulder-keys", action="store_true", help="the boxes have SHIFT and LIVE keys: test them")
    parser.add_argument("--no-serial", action="store_true", help="do not burn or check serial numbers")
    parser.add_argument("--board", choices=tuple(BOARD_CHOICES), help="board to flash: pico2 uses the plus UF2")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--bare", action="store_true", help="flash a Pico before it is fitted to a PCB")
    mode.add_argument("--check-only", action="store_true", help="check a previously flashed Pico after PCB assembly")
    parser.add_argument("--dry-run", action="store_true", help="show the steps and write nothing")
    args = parser.parse_args(argv)
    mac = mac or Mac()
    log = args.log or default_log(args.release)
    try:
        try:
            names = (os.listdir(args.release) if os.path.isdir(args.release) else [])
            multiple = len([n for n in names if re.fullmatch(r"313box-.*\.uf2", n)]) > 1
            detected = (next((release_board(v.boot_out) for v in mac.volumes()
                              if release_board(v.boot_out)), None) if multiple and not args.board else None)
            board = args.board or detected
            release = load_release(args.release, args.lib, board)
            if args.board and multiple:
                seen = next((release_board(v.boot_out) for v in mac.volumes()
                             if release_board(v.boot_out)), None)
                if seen and seen != release.manifest.board:
                    raise Stop("This board is %s, but --board %s selects %s" %
                               (seen, args.board, release.manifest.board), "Choose the matching --board.")
        except OSError as problem:
            raise Stop("The release or the lib folder cannot be read: %s" % problem, "Check both folders.") from problem
        if args.dry_run:
            return dry_run(mac, release, log, read_log(log), not args.no_serial, args.bare, args.check_only)
        if not args.no_serial and not args.check_only and not mac.has_picotool():
            raise Stop("picotool is not installed", "brew install picotool, or use --no-serial.")
        start_log(log)
        mac.ports()
    except Stop as stop:
        mac.say("STOP: %s\nNEXT: %s" % (stop.what, stop.next_step))
        return 1
    except ImportError:
        mac.say("STOP: pyserial is not installed\nNEXT: pip install pyserial")
        return 1
    mac.say(describe_release(release))
    mac.say("Log: %s" % log)
    if not args.check_only:
        mac.say("Every file of the release replaces the one on the box, my_box.py and project.json too.")
    last = 0
    while True:
        try:
            answer = mac.ask("\nBox number (or Enter to finish):")
        except (EOFError, KeyboardInterrupt):
            return last
        if not answer:
            return last
        box = box_number(answer)
        if box is None:
            mac.say("Type a number from 1 to 99.")
            continue
        try:
            rows = read_log(log)
            if already_passed(rows, box) and not mac.yes("Box %d already passed. Do it again?" % box):
                continue
        except (EOFError, KeyboardInterrupt):
            return last
        except Stop as stop:
            mac.say("STOP: %s\nNEXT: %s" % (stop.what, stop.next_step))
            return 1
        if args.check_only:
            try:
                result, rows = check_only(mac, release, box, rows, args.shoulder_keys,
                                          datetime.datetime.now().astimezone())
                rewrite_log(log, rows)
            except Stop as stop:
                mac.say("STOP: %s\nNEXT: %s" % (stop.what, stop.next_step))
                last = 1
                continue
            except OSError as problem:
                mac.say("STOP: The log could not be updated: %s" % problem)
                return 1
            last = result
            continue
        row = do_box(mac, release, box, rows, args.shoulder_keys, lambda: datetime.datetime.now().astimezone(),
                     None if args.no_serial else lambda burning: add_row(log, burning),
                     moved_off_folder(log, box, datetime.datetime.now()), args.bare)
        try:
            add_row(log, row)
        except OSError as problem:
            mac.say("The log could not be written (%s). Write this down: %s" % (problem, ",".join(row)))
            return 1
        last = 0 if row[3] in ("PASS", "FLASHED-UNCHECKED") else 1


if __name__ == "__main__":
    sys.exit(main())
