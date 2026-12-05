"""firmware/tools/flash_box.py flashes and checks the boxes. No hardware here: the decisions are plain functions, and
the walk from boot drive to PASS runs against a pretend box made of folders.
Run from the repo root: python3 -m unittest discover -s firmware/tests -v"""
import contextlib
import datetime
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import box_hands_steps  # noqa: E402
import box_serial  # noqa: E402
import flash_box  # noqa: E402
from flash_box import BOOT, DRIVE, Port, Stop, Volume  # noqa: E402

COMMIT = "0123456789abcdef0123456789abcdef01234567"
VERSION = "Adafruit CircuitPython 10.3.2-dirty on 2026-11-27; Waveshare RP2350-Plus with rp2350"
UID = "0A1B2C3D4E5F6071"
INFO_UF2 = "UF2 Bootloader v1.0\r\nModel: Raspberry Pi RP2350\r\nBoard-ID: RP2350\r\n"
BOOT_OUT = "%s\r\nBoard ID:waveshare_rp2350_plus\r\nUID:%s\r\nboot.py output:\r\n" % (VERSION, UID)
BOX_PORT = Port("/dev/cu.usbmodem1", "313 Box", 0x2E8A, UID)
DRIVE_FILES = {"boot.py": b"boot", "code.py": b"code", "my_box.py": b"mine", "sounds/kick.wav": b"k" * 900}
LIB_FILES = {name + ".mpy": name.encode() for name in (
    "adafruit_lsm6ds", "adafruit_apds9960", "adafruit_register", "adafruit_bus_device",
    "adafruit_displayio_sh1106", "adafruit_displayio_ssd1306", "adafruit_vl53l0x")}
LIB_FILES["adafruit_display_text/label.mpy"] = b"label"
FACTS = ("FACT version 10.3.2-dirty on 2026-11-27\r\nFACT frozen True\r\nFACT box box/__init__.py\r\n"
         "FACT mixer 2048\r\nFACT recoveries True\r\nFACT serial 313-007\r\nDONE 1\r\n")


def make_uf2(version=VERSION):
    """A UF2 like the real ones: 256 bytes of program in each 512-byte block. The version runs across two blocks."""
    image = b"\0" * 230 + version.encode() + b"\0"
    image += b"\0" * (-len(image) % 256)
    blocks = b""
    for at in range(0, len(image), 256):
        head = b"UF2\nWQ]\x9e" + b"\0" * 8 + (256).to_bytes(4, "little") + b"\0" * 12
        blocks += head + image[at:at + 256] + b"\0" * 220 + b"\x30\x6f\xb1\x0a"
    return blocks


def make_otp(chip=UID, rows=()):
    """A board's one-time memory as picotool dumps it: the chip's own number, and any rows given as (row, raw value)."""
    dump = bytearray(box_serial.DUMP_BYTES)
    own = [(row, box_serial.ecc(int(chip[4 * n:4 * n + 4], 16))) for n, row in enumerate(box_serial.CHIP_ID_ROWS)]
    for row, value in [*own, *rows]:
        dump[4 * row:4 * row + 4] = value.to_bytes(4, "little")
    return dump


ECC_FROM_PICOTOOL = {0x0000: 0x000000, 0x0001: 0x230001, 0x8000: 0x158000, 0xFFFF: 0x1EFFFF,
                     0x3301: 0x013301, 0x3731: 0x2D3731, 0xCB5F: 0x16CB5F, 0x1234: 0x191234}


def burned(serial, count=box_serial.serialno.ROWS):
    """The rows of a serial, or the first few of them."""
    return list(zip(box_serial.BURN_ROWS, map(box_serial.ecc, box_serial.serialno.encode(serial))))[:count]


UF2 = make_uf2()
NAME = "313box-%s-cp10.3.2" % COMMIT[:12]


def manifest_text(uf2=UF2, files=None):
    files = DRIVE_FILES if files is None else files
    return ("firmware: %s.uf2\nsha256: %s\nrepo commit: %s (main)\n"
            "circuitpython: 10.3.2 at b443389, board waveshare_rp2350_plus, built with FREEZE=1\n"
            "frozen: firmware/CIRCUITPY/lib/box at 0123456789ab\nbuilt: 2026-11-27 01:02 UTC\n"
            "patches applied:\n  %s  0001-a.patch\ndrive files (313box-0123456789ab-CIRCUITPY/):\n%s"
            "libraries: not included; install firmware/requirements.txt (see docs/flashing.md)\n"
            % (NAME, flash_box.sha256(uf2), COMMIT, "f" * 64,
               "".join("  %s  %s\n" % (flash_box.sha256(data), path) for path, data in sorted(files.items()))))


def put(folder, files):
    for path, data in files.items():
        full = os.path.join(folder, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)


def hands_output(**got):
    """What box_check.py --hands prints. got: results that are not a pass, by name with _ for spaces."""
    lines = ["Hands check on /dev/x.", "  Press pad 1: bottom row, first from the left"]
    for name in box_hands_steps.expected():
        answer = got.get(name.replace(" ", "_"))
        lines.append("PASS  " + name if answer is None else "FAIL  %s   got %r, wanted %r" % (name, answer, name))
    return "\n".join(lines) + "\n30 checks, some failed\n"


NO_SHOULDERS = {"key_SHIFT": "nothing happened", "key_LIVE": "nothing happened"}


class TempCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = temp.name
        self.releases = os.path.join(self.temp, "releases")
        self.lib = os.path.join(self.temp, "lib")
        put(self.releases, {NAME + ".uf2": UF2, NAME + ".txt": manifest_text().encode()})
        put(os.path.join(self.releases, "313box-0123456789ab-CIRCUITPY"), DRIVE_FILES)
        put(self.lib, LIB_FILES)

    def load(self):
        return flash_box.load_release(self.releases, self.lib)

    def stops(self, words, call, *args):
        with self.assertRaises(Stop) as caught:
            call(*args)
        self.assertIn(words, caught.exception.what)
        self.assertTrue(caught.exception.next_step)


class TheRelease(TempCase):
    def test_two_board_release_and_plain_pico_mapping(self):
        plus = NAME + "-waveshare_rp2350_plus"
        wifi = NAME + "-raspberry_pi_pico2_w"
        os.remove(os.path.join(self.releases, NAME + ".uf2"))
        os.remove(os.path.join(self.releases, NAME + ".txt"))
        for stem, board in ((plus, flash_box.BOARD), (wifi, flash_box.PICO2W)):
            text = manifest_text().replace(NAME + ".uf2", stem + ".uf2")
            text = text.replace("board waveshare_rp2350_plus,", "board %s," % board)
            text += "board: %s\n" % board
            put(self.releases, {stem + ".uf2": UF2, stem + ".txt": text.encode()})
        self.assertEqual(flash_box.load_release(self.releases, self.lib, "pico2").manifest.board, flash_box.BOARD)
        self.assertEqual(flash_box.load_release(self.releases, self.lib, "pico2w").manifest.board, flash_box.PICO2W)
        self.stops("Cannot choose a UF2", flash_box.load_release, self.releases, self.lib)

    def test_explicit_board_rejects_wrong_single_image(self):
        self.stops("selected UF2 is for", flash_box.load_release, self.releases, self.lib, "pico2w")

    def test_manifest_board_line_must_agree_with_build_line(self):
        put(self.releases, {NAME + ".txt": (manifest_text() + "board: raspberry_pi_pico2_w\n").encode()})
        self.stops("two different boards", self.load)

    def test_a_good_release_loads_as_one_plan(self):
        release = self.load()
        self.assertEqual(release.manifest.commit, COMMIT)
        self.assertEqual(release.uf2, UF2)
        self.assertEqual(release.files["sounds/kick.wav"], b"k" * 900)
        self.assertEqual(release.files["lib/adafruit_display_text/label.mpy"], b"label")
        self.assertEqual(len(release.files), len(DRIVE_FILES) + len(LIB_FILES))

    def test_the_uf2_itself_can_be_named(self):
        path = os.path.join(self.releases, NAME + ".uf2")
        self.assertEqual(flash_box.load_release(path, self.lib).uf2, UF2)

    def test_a_changed_firmware_is_refused(self):
        put(self.releases, {NAME + ".uf2": UF2[:-1] + b"!"})
        self.stops("does not match the checksum", self.load)

    def test_a_changed_missing_or_extra_drive_file_is_refused(self):
        drive = os.path.join(self.releases, "313box-0123456789ab-CIRCUITPY")
        put(drive, {"code.py": b"other"})
        self.stops("code.py does not match", self.load)
        os.remove(os.path.join(drive, "code.py"))
        self.stops("code.py is missing", self.load)
        put(drive, {"code.py": b"code", "extra.py": b""})
        self.stops("extra.py is not in the manifest", self.load)

    def test_mac_clutter_is_not_part_of_a_release(self):
        put(os.path.join(self.releases, "313box-0123456789ab-CIRCUITPY"), {".DS_Store": b"x", "._code.py": b"x"})
        put(self.lib, {".DS_Store": b"x", "__pycache__/a.pyc": b"x"})
        self.assertEqual(len(self.load().files), len(DRIVE_FILES) + len(LIB_FILES))

    def test_another_releases_manifest_is_refused(self):
        put(self.releases, {NAME + ".txt": manifest_text().replace(COMMIT, "f" * 40).encode()})
        self.stops("does not match the commit", self.load)

    def test_a_cut_off_or_missing_manifest_is_refused(self):
        put(self.releases, {NAME + ".txt": manifest_text()[:200].encode()})
        self.stops("not complete", self.load)
        os.remove(os.path.join(self.releases, NAME + ".txt"))
        self.stops("manifest cannot be used", self.load)

    def test_two_releases_in_one_folder_are_refused(self):
        put(self.releases, {"313box-ffffffffffff-cp10.3.2.uf2": UF2})
        self.stops("Cannot choose a UF2", self.load)

    def test_a_release_for_another_board_is_refused(self):
        put(self.releases, {NAME + ".txt": manifest_text().replace("waveshare_rp2350_plus", "pico2").encode()})
        self.stops("for the board pico2", self.load)

    def test_a_saved_lib_with_box_in_it_is_refused(self):
        put(self.lib, {"box/__init__.py": b""})
        self.stops("has `box` in it", self.load)

    def test_a_saved_lib_with_a_library_missing_is_refused(self):
        os.remove(os.path.join(self.lib, "adafruit_displayio_sh1106.mpy"))
        self.stops("no adafruit_displayio_sh1106", self.load)

    def test_the_libraries_asked_for_here_are_the_ones_in_requirements(self):
        with open(flash_box.REQUIREMENTS, encoding="utf-8") as f:
            required = flash_box.required_libraries(f.read())
        self.assertEqual(flash_box.lib_problems(LIB_FILES, required), [])
        self.assertGreaterEqual(len(required), 7)

    def test_links_are_refused(self):
        os.symlink(os.path.join(self.temp, "releases"), os.path.join(self.lib, "linked"))
        self.stops("is a link", self.load)

    def test_paths_the_tool_will_not_write(self):
        for path in ("", "/etc/x", "../x", "a/../../x", "a//b", "a\\b", "lib/box/hw.py", "lib/BOX/hw.py", "lib/box",
                     "box/__init__.py", "Box.py", "box.mpy"):
            self.stops("will not copy", flash_box.safe_path, path)
        for path in ("code.py", "my_box.py", "lib/adafruit_x/a.mpy", "lib/boxer.py"):
            self.assertEqual(flash_box.safe_path(path), path)

    def test_fat_path_collisions_are_rejected_before_copying(self):
        self.stops("Conflicting paths", flash_box.plan_files, {"lib/A.mpy": b"1"}, {"a.mpy": b"2"})
        self.stops("Conflicting paths", flash_box.plan_files, {"lib": b"1"}, {"a.mpy": b"2"})

    def test_a_file_in_both_places_is_refused(self):
        self.stops("Conflicting paths", flash_box.plan_files, {"lib/a.mpy": b"1"}, {"a.mpy": b"2"})


def boot_volume(**change):
    return Volume("/Volumes/RP2350", BOOT, INFO_UF2, None, True, True, True, "disk4s1")._replace(**change)


def drive_volume(**change):
    return Volume("/Volumes/CIRCUITPY", DRIVE, None, BOOT_OUT, True, True, True, "disk4s1")._replace(**change)


class WhatMayBeWrittenTo(TempCase):
    def test_the_right_drives(self):
        self.assertIsNone(flash_box.volume_problem(boot_volume(), BOOT))
        self.assertIsNone(flash_box.volume_problem(drive_volume(), DRIVE))

    def test_each_thing_that_rules_a_drive_out(self):
        for change, words in (({"name": "RP2350 1", "path": "/Volumes/RP2350 1"}, "name"),
                              ({"path": "/Volumes/Elsewhere"}, "name"),
                              ({"mounted": False}, "left-over folder"), ({"info_uf2": None}, "no INFO_UF2.TXT"),
                              ({"boot_out": BOOT_OUT}, "both"), ({"usb": False}, "USB"), ({"fat": False}, "FAT"),
                              ({"info_uf2": INFO_UF2.replace("RP2350", "RPI-RP2")}, "not from an RP2350")):
            self.assertIn(words, flash_box.volume_problem(boot_volume(**change), BOOT) or "", change)
        for change, words in (({"name": "NO NAME"}, "name"), ({"boot_out": None}, "no boot_out.txt"),
                              ({"boot_out": BOOT_OUT.replace("waveshare_rp2350_plus", "pico")}, "supported"),
                              ({"info_uf2": INFO_UF2}, "both"), ({"usb": False}, "USB"),
                              ({"mounted": False}, "left-over folder"), ({"fat": False}, "FAT")):
            self.assertIn(words, flash_box.volume_problem(drive_volume(**change), DRIVE) or "", change)

    def test_the_drive_being_waited_for(self):
        self.assertIsNone(flash_box.find_drive([], [], BOOT))
        self.assertEqual(flash_box.find_drive([boot_volume()], [], BOOT), boot_volume())
        self.assertIsNone(flash_box.find_drive([boot_volume()], [], DRIVE), "still the boot drive: keep waiting")
        self.assertIsNone(flash_box.find_drive([drive_volume()], [BOX_PORT], BOOT))
        self.assertEqual(flash_box.find_drive([drive_volume()], [BOX_PORT], DRIVE), drive_volume())

    def test_a_wrong_drive_is_refused_not_waited_for(self):
        self.stops("Not writing to", flash_box.find_drive, [drive_volume(boot_out=None)], [], DRIVE)
        rp2040 = boot_volume(name="RPI-RP2", path="/Volumes/RPI-RP2", info_uf2="Board-ID: RPI-RP2\n")
        self.stops("Not writing to", flash_box.find_drive, [rp2040], [], BOOT)

    def test_two_boxes_are_refused_however_they_show(self):
        second = BOX_PORT._replace(device="/dev/cu.usbmodem2", serial="FFFF")
        bare = Port("/dev/cu.usbmodem3", "RP2350-Plus", 0x2E8A, "EEEE")
        for volumes, ports in (([boot_volume(), drive_volume()], []),
                               ([drive_volume(), drive_volume(name="CIRCUITPY 1", path="/Volumes/CIRCUITPY 1")], []),
                               ([boot_volume()], [BOX_PORT]), ([], [BOX_PORT, second]), ([], [BOX_PORT, bare]),
                               ([drive_volume()], [BOX_PORT, second])):
            self.stops("More than one board", flash_box.only_one_box, volumes, ports)
            self.stops("More than one board", flash_box.find_drive, volumes, ports, BOOT)
            self.stops("More than one board", flash_box.find_drive, volumes, ports, DRIVE)

    def test_one_box_with_two_serial_ports_is_one_box(self):
        ports = [BOX_PORT, BOX_PORT._replace(device="/dev/cu.usbmodem2")]
        self.assertEqual(flash_box.board_ports(ports), [BOX_PORT])

    def test_other_things_plugged_in_do_not_matter(self):
        ports = [Port("/dev/cu.Bluetooth", None, None, None), Port("/dev/cu.usbserial", "FT232", 0x0403, "A1")]
        stick = Volume("/Volumes/STICK", "STICK", None, None, True, True, True, "disk9s1")
        self.assertEqual(flash_box.only_one_box([stick, drive_volume()], ports), (drive_volume(), None))

    def test_the_board_number(self):
        self.assertEqual(flash_box.board_uid(BOOT_OUT), UID)
        self.assertIsNone(flash_box.board_uid("nothing"))
        self.assertTrue(flash_box.same_board(UID, UID.lower()))
        self.assertFalse(flash_box.same_board(UID, "FFFF"))
        self.assertIsNone(flash_box.same_board(None, UID))

    def test_the_firmware_that_is_running_must_be_the_one_copied(self):
        release = self.load()
        self.assertEqual(flash_box.uf2_version(UF2), VERSION)
        self.assertIsNone(flash_box.boot_out_problem(BOOT_OUT, release))
        self.assertIn("not", flash_box.boot_out_problem(BOOT_OUT.replace("-27", "-22"), release))
        self.assertIn("not", flash_box.boot_out_problem(BOOT_OUT.replace("-dirty", ""), release))
        self.assertIn("unknown", flash_box.boot_out_problem("", release))

    def test_a_matching_manifest_does_not_make_an_invalid_uf2_flashable(self):
        bad_magic = b"x" + UF2[1:]
        for uf2 in (make_uf2("nothing"), bad_magic, UF2[:-1], make_uf2(VERSION.replace("10.3.2", "10.3.20"))):
            with self.subTest(uf2=uf2[:16]):
                manifest = flash_box.parse_manifest(manifest_text(uf2))
                problems = flash_box.release_problems(NAME + ".uf2", uf2, manifest, DRIVE_FILES)
                self.assertTrue(any("build identification" in message for message in problems))

    def test_files_read_back(self):
        plan = {"a": b"1234", "b": b"1234", "c": b"1234", "d": b"1234"}
        good = (4, flash_box.sha256(b"1234"))
        found = {"a": good, "b": None, "c": (3, "x"), "d": (4, "x")}
        self.assertEqual(flash_box.differences(plan, found),
                         ["b is missing", "c is 3 bytes, not 4", "d has the right size and the wrong contents"])
        self.assertEqual(flash_box.differences({"a": b"1234"}, {"a": good}), [])

    def test_code_that_would_change_what_the_box_runs(self):
        plan = {"code.py": b"", "my_box.py": b"", "lib/adafruit_a.mpy": b"", "lib/adafruit_b/x.mpy": b""}
        fine = ["code.py", "Code.py", "my_box.py", "lib/", "lib/adafruit_a.mpy", "lib/adafruit_b/", "boot_out.txt",
                "lib/adafruit_b/x.mpy", "lib/box/", "lib/box/hw.py", "lib/other.txt", "notes.txt", "sounds/",
                "sounds/a.wav", "._code.py", ".Trashes/", ".Trashes/501/x.py", "boxer.txt"]
        self.assertEqual(flash_box.stray_code(fine, plan), [])
        for path in ("code.txt", "main.py", "main.txt", "boot.py", "boot.txt", "code.py.txt", "safemode.py",
                     "settings.toml", "lib/typing.py", "lib/circuitpython_typing/__init__.mpy", "lib/other/box/y.py",
                     "CODE.TXT", "helper.py", "adafruit_a.mpy", "pack/__init__.py", "box/", "Box.py", "box.mpy",
                     "lib/adafruit_a.py", "lib/adafruit_a/__init__.py", "lib/adafruit_b/x.py"):
            self.assertEqual(flash_box.stray_code(fine + [path], plan), [path.rstrip("/")], path)


class TheChecksOnTheBox(unittest.TestCase):
    def test_a_box_on_the_event_firmware(self):
        self.assertEqual(flash_box.fact_problems(FACTS, "10.3.2"), [])

    def test_each_wrong_answer(self):
        for old, new in (("10.3.2", "10.3.20"), ("frozen True", "frozen False"),
                         ("box/__init__.py", "/lib/box/__init__.py"), ("2048", "4096"),
                         ("recoveries True", "recoveries False"), ("FACT mixer 2048\r\n", "")):
            self.assertTrue(flash_box.fact_problems(FACTS.replace(old, new), "10.3.2"), new)
        self.assertTrue(flash_box.fact_problems("no answer", "10.3.2"))

    def test_the_facts_program_asks_for_every_fact(self):
        compile(flash_box.FACTS, "facts", "exec")
        for name in ("version", "frozen", "box", "mixer", "recoveries"):
            self.assertIn('print("FACT", "%s"' % name, flash_box.FACTS)
        compile(flash_box.REBOOT_TO_BOOT_DRIVE, "reboot", "exec")

    def hands(self, shoulder_keys=False, **got):
        return flash_box.hands_problems(hands_output(**got), box_hands_steps.expected(), shoulder_keys)

    def test_hands(self):
        self.assertEqual(self.hands(), [])
        self.assertEqual(self.hands(**NO_SHOULDERS), [])
        self.assertEqual(len(self.hands(pad_7="nothing happened", **NO_SHOULDERS)), 1)

    def test_missing_shoulder_keys_count_when_the_box_should_have_them(self):
        self.assertEqual(len(self.hands(True, **NO_SHOULDERS)), 2)

    def test_a_shoulder_key_that_misbehaves_is_a_fault(self):
        self.assertTrue(self.hands(key_SHIFT="key SHIFT stayed down"))
        self.assertTrue(self.hands(key_LIVE="pad 3 answered"))

    def test_a_hands_check_that_did_not_finish_is_not_a_pass(self):
        cut = hands_output().replace("PASS  pad 9\n", "")
        self.assertEqual(flash_box.hands_problems(cut, box_hands_steps.expected(), False),
                         ["the hands check did not finish"])


class TheLog(TempCase):
    WHEN = datetime.datetime(2026, 11, 28, 9, 30, tzinfo=datetime.timezone.utc)

    def test_existing_serial_log_is_upgraded_without_losing_rows(self):
        path = os.path.join(self.temp, "old-log.csv")
        put(self.temp, {"old-log.csv": (",".join(flash_box.OLD_LOG_COLUMNS) +
                                        "\n7,0123456789ab,2026-11-28T09:30:00+00:00,PASS,,," + UID +
                                        ",313-007\n").encode()})
        flash_box.start_log(path)
        rows = flash_box.read_log(path)
        self.assertEqual((len(rows), rows[0]["serial"], rows[0]["board"]), (1, "313-007", ""))
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.readline().strip().split(","), flash_box.LOG_COLUMNS)

    def test_numbers(self):
        self.assertEqual([flash_box.box_number(t) for t in (" 7 ", "19", "0", "100", "-1", "x", "", "²")],
                         [7, 19, None, None, None, None, None, None])

    def test_rows_are_added_and_read_back(self):
        path = os.path.join(self.temp, "log.csv")
        flash_box.start_log(path)
        flash_box.start_log(path)
        flash_box.add_row(path, flash_box.log_row(3, COMMIT, self.WHEN, ("copy files", "no\nroom, at all"), None))
        flash_box.add_row(path, flash_box.log_row(3, COMMIT, self.WHEN, None, UID))
        rows = flash_box.read_log(path)
        self.assertEqual([(r["box"], r["commit"], r["result"], r["step"], r["note"], r["board_id"]) for r in rows],
                         [("3", COMMIT[:12], "FAIL", "copy files", "no room, at all", ""),
                          ("3", COMMIT[:12], "PASS", "", "", UID)])
        self.assertEqual(rows[0]["time"], "2026-11-28T09:30:00+00:00")
        self.assertTrue(flash_box.already_passed(rows, 3))
        self.assertFalse(flash_box.already_passed(rows[:1], 3))
        self.assertFalse(flash_box.already_passed(rows, 4))
        self.assertEqual(flash_box.other_number(rows, 4, UID), "3")
        self.assertIsNone(flash_box.other_number(rows, 3, UID))
        self.assertIsNone(flash_box.other_number(rows, 4, None))

    def test_some_other_csv_is_left_alone(self):
        path = os.path.join(self.temp, "log.csv")
        put(self.temp, {"log.csv": b"name,money\na,1\n"})
        self.stops("is not a box log", flash_box.start_log, path)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), b"name,money\na,1\n")

    def test_the_banner_is_large(self):
        for word in ("PASS", "FAIL"):
            self.assertEqual(len(flash_box.banner(word).splitlines()), 5)


class PretendMac(flash_box.Mac):
    """One pretend box. Its state is what shows on USB: boot, drive, hidden (running), or gone."""

    def __init__(self, temp, state="gone"):
        self.temp, self.state = temp, state
        self.clock, self.said, self.questions, self.calls = 0.0, [], [], []
        self.no_to = ()                     # questions with these words are answered no
        self.old_boot_py = False            # a box that already had boot.py hides its drive after flashing
        self.hold_mute = True
        self.serial = UID
        self.facts_text, self.hands_text, self.engine_code = FACTS, hands_output(**NO_SHOULDERS), 0
        self.boot_out = BOOT_OUT
        self.boot, self.drive = os.path.join(temp, BOOT), os.path.join(temp, DRIVE)
        put(self.boot, {"INFO_UF2.TXT": INFO_UF2.encode()})
        put(self.drive, {"boot_out.txt": self.boot_out.encode()})
        self.writes = []
        self.takes_firmware = True
        self.otp, self.typed, self.picotools = make_otp(), "7", True
        self.corrupts = None                # a path whose contents go bad between the write and the read back

    # what is plugged in
    def volumes(self):
        if self.state == "boot":
            return [boot_volume(path=self.boot)]
        return [drive_volume(path=self.drive, boot_out=self.boot_out)] if self.state == "drive" else []

    def ports(self):
        return [BOX_PORT._replace(serial=self.serial)] if self.state in ("drive", "hidden") else []

    def is_drive(self, volume):
        shown = {"boot": (BOOT, self.boot), "drive": (DRIVE, self.drive)}.get(self.state, ("", ""))
        return os.stat(shown[1]).st_dev if volume.name == shown[0] else None

    # what the tool does
    def write_file(self, path, data):
        self.writes.append(os.path.relpath(path, self.temp))
        super().write_file(path, data)

    def write_firmware(self, path, data):
        self.writes.append(os.path.relpath(path, self.temp))
        super().write_firmware(path, data)
        if self.takes_firmware:
            self.state = "hidden" if self.old_boot_py else "drive"

    def remount(self, volume):
        self.calls.append("remount")
        if self.corrupts:
            put(self.drive, {self.corrupts: b"bad!"})
        return True

    def eject(self, volume):
        self.calls.append("eject")
        return True

    def reboot_to_boot_drive(self, port):
        self.calls.append("reboot")
        self.state = "boot"
        return True

    def facts(self, port):
        return self.facts_text

    def version(self, port):
        self.calls.append("version")
        return "FACT version 10.3.2-dirty on 2026-11-27\nDONE 1\n"

    def has_picotool(self):
        return self.picotools

    def read_otp(self):
        if self.state != "boot":
            raise OSError("No accessible RP-series devices in BOOTSEL mode were found")
        return bytes(self.otp)

    def burn_row(self, chip, row, value):
        self.calls.append("burn 0x%03x" % row)
        assert chip == box_serial.chip_id(self.otp) and row in box_serial.BURN_ROWS
        old = int.from_bytes(self.otp[4 * row:4 * row + 4], "little")
        self.otp[4 * row:4 * row + 4] = (old | box_serial.ecc(value)).to_bytes(4, "little")      # bits only ever go on

    def run_check(self, port, hands):
        self.calls.append("hands" if hands else "engine")
        return (1, self.hands_text) if hands else (self.engine_code, "")

    # the person
    def say(self, text=""):
        self.said.append(text)
        if "Hold the BOOT button" in text:
            self.state = "boot"
        elif "hold MUTE" in text and self.hold_mute:
            self.state = "drive"
        elif "Count to three" in text:
            self.state = "gone"
            self.plug_in_at = self.clock + 5

    def ask(self, question):
        self.questions.append(question)
        if "Box number" in question:
            return ""
        if "Type the box number again" in question:
            return self.typed
        return "n" if any(words in question for words in self.no_to) else "y"

    def now(self):
        return self.clock

    def sleep(self, seconds):
        self.clock += seconds
        if getattr(self, "plug_in_at", None) and self.clock >= self.plug_in_at:
            self.plug_in_at, self.state = None, "hidden"
            self.old_boot_py = True


BURNS = ["burn 0x%03x" % row for row in (0xC00, 0xC01, 0xC02, 0xC03, 0xC04)]


class OneBoxCase(TempCase):
    def setUp(self):
        super().setUp()
        self.mac = PretendMac(os.path.join(self.temp, "volumes"))
        self.release = self.load()

    def go(self, rows=(), shoulder_keys=False, box=7, with_serial=True, keep=None, bare=False):
        self.recorded = []
        return flash_box.do_box(self.mac, self.release, box, list(rows), shoulder_keys, lambda: TheLog.WHEN,
                                self.record if with_serial else None, keep, bare)

    def record(self, row):
        self.recorded.append((row, list(self.mac.calls)))

    def fails_at(self, step, words, **how):
        row = self.go(**how)
        self.assertEqual((row[3], row[4]), ("FAIL", step), row)
        self.assertIn(words, row[5])
        said = "\n".join(self.mac.said)
        self.assertIn("BOX %s FAILED" % row[0], said)
        self.assertIn("NEXT: ", said)
        return row

    def drive_files(self):
        files = flash_box.read_tree(self.mac.drive)
        files.pop("boot_out.txt")
        return files


class OneBox(OneBoxCase):
    def test_bare_flash_stops_after_version_and_logs_identity(self):
        row = self.go(keep=os.path.join(self.temp, "backup"), bare=True)
        self.assertEqual(row[3], "FLASHED-UNCHECKED")
        self.assertEqual(row[6:], [UID, "313-007", flash_box.BOARD, flash_box.sha256(UF2)])
        self.assertEqual(self.mac.calls, BURNS + ["remount", "version"])
        self.assertFalse(any("Screen:" in q or "Headphones:" in q for q in self.mac.questions))

    def test_bare_hidden_drive_sends_operator_to_recovery(self):
        self.mac.old_boot_py = True
        row = self.go(keep=os.path.join(self.temp, "backup"), bare=True)
        self.assertEqual((row[3], row[4]), ("FAIL", "CIRCUITPY drive"))
        self.assertIn("safe mode", "\n".join(self.mac.said))

    def test_bare_no_serial_still_flashes_and_checks_version(self):
        self.mac.read_otp = mock.Mock(side_effect=AssertionError("read"))
        row = self.go(with_serial=False, bare=True)
        self.assertEqual((row[3], row[7]), ("FLASHED-UNCHECKED", ""))
        self.assertEqual(self.mac.calls, ["remount", "version"])

    def test_bare_wrong_serial_version_fails(self):
        self.mac.version = lambda port: "FACT version 9.0.0\n"
        self.fails_at("firmware check", "did not report CircuitPython", bare=True)

    def test_board_mismatch_is_refused_before_files(self):
        self.mac.boot_out = BOOT_OUT.replace(flash_box.BOARD, flash_box.PICO2W)
        self.fails_at("CIRCUITPY drive", "copied UF2")
        self.assertEqual(self.drive_files(), {})

    def test_recordings_are_backed_up_before_cleanup(self):
        keep = os.path.join(self.temp, "recordings-backup")
        put(self.mac.drive, {"lesson.py": b"lesson", "sounds/my-take.wav": b"my take"})
        self.assertEqual(self.go(keep=keep)[3], "PASS")
        self.assertEqual(flash_box.read_tree(keep), {"lesson.py": b"lesson", "sounds/my-take.wav": b"my take"})
        self.assertNotIn("sounds/my-take.wav", self.drive_files())

    def test_empty_unknown_folder_is_backed_up(self):
        os.makedirs(os.path.join(self.mac.drive, "old-lessons"))
        keep = os.path.join(self.temp, "empty-backup")
        self.assertEqual(self.go(keep=keep)[3], "PASS")
        self.assertTrue(os.path.isdir(os.path.join(keep, "old-lessons")))

    def test_a_new_board_from_plug_in_to_pass(self):
        row = self.go()
        self.assertEqual(row[:8], ["7", COMMIT[:12], "2026-11-28T09:30:00+00:00", "PASS", "", "", UID, "313-007"])
        self.assertEqual(row[8:], [flash_box.BOARD, flash_box.sha256(UF2)])
        self.assertEqual(self.drive_files(), self.release.files)
        with open(os.path.join(self.mac.boot, NAME + ".uf2"), "rb") as f:
            self.assertEqual(f.read(), UF2)
        self.assertEqual(self.mac.calls, BURNS + ["remount", "eject", "engine", "hands"])
        self.assertEqual(box_serial.held(self.mac.otp), "313-007")
        self.assertIn("BOX 7 IS GOOD", "\n".join(self.mac.said))

    def test_the_files_circuitpython_puts_on_a_new_board_are_fine(self):
        put(self.mac.drive, {"settings.toml": b"", "code.py": b'print("Hello World!")\n', "sd/placeholder.txt": b"SD",
                             ".fseventsd/no_log": b"", ".metadata_never_index": b"", ".Trashes": b""})
        os.makedirs(os.path.join(self.mac.drive, "lib"))
        self.assertEqual(self.go(keep=os.path.join(self.temp, "initial-backup"))[3], "PASS")
        self.assertEqual(self.drive_files()["code.py"], b"code")

    def test_a_settings_file_with_something_in_it_is_not_fine(self):
        put(self.mac.drive, {"settings.toml": b"CIRCUITPY_PYSTACK_SIZE=1"})
        self.fails_at("copy files", "settings.toml")

    def test_running_it_again_ends_in_the_same_place_and_rewrites_only_the_firmware(self):
        self.go()
        before = self.drive_files()
        self.mac.writes, self.mac.state = [], "gone"
        self.assertEqual(self.go()[3], "PASS")
        self.assertEqual(self.drive_files(), before)
        self.assertEqual(self.mac.writes, [os.path.join(BOOT, NAME + ".uf2")])

    def test_a_box_whose_drive_is_hidden_is_asked_for_mute(self):
        self.mac.old_boot_py = True
        self.assertEqual(self.go()[3], "PASS")
        self.assertTrue(any("hold MUTE" in text for text in self.mac.said))

    def test_no_mute_no_drive(self):
        self.mac.old_boot_py, self.mac.hold_mute = True, False
        self.fails_at("CIRCUITPY drive", "No CIRCUITPY drive")

    def test_a_running_box_is_restarted_only_on_a_yes(self):
        self.mac.state = "hidden"
        self.go()
        self.assertEqual(self.mac.calls[0], "reboot")
        self.mac.state, self.mac.calls, self.mac.no_to = "hidden", [], ("may I restart",)
        self.go()
        self.assertNotIn("reboot", self.mac.calls)

    def test_unknown_drive_files_are_backed_up_before_removal(self):
        put(self.mac.drive, {"lib/box/hw.py": b"old", "lib/box/deep/x.py": b"old", "lib/boxer.txt": b"keep",
                             "notes.txt": b"keep", "lib/other/box/y.txt": b"keep"})
        keep = os.path.join(self.temp, "backup")
        self.assertEqual(self.go(keep=keep)[3], "PASS")
        files = self.drive_files()
        kept = {"lib/boxer.txt": b"keep", "notes.txt": b"keep", "lib/other/box/y.txt": b"keep"}
        self.assertEqual(files, self.release.files)
        self.assertEqual(flash_box.read_tree(keep), kept)

    def test_a_box_folder_at_the_top_of_the_drive_stops_before_any_copy(self):
        put(self.mac.drive, {"box/__init__.py": b"theirs"})
        self.fails_at("copy files", "not from this release: box")
        self.assertEqual(self.drive_files(), {"box/__init__.py": b"theirs"})

    def test_a_code_txt_or_another_stray_is_never_a_pass(self):
        put(self.mac.drive, {"code.txt": b"theirs"})
        self.fails_at("copy files", "code.txt")
        self.assertEqual(self.drive_files(), {"code.txt": b"theirs"})

    def test_stray_code_is_moved_to_the_mac_on_a_yes_and_the_box_passes(self):
        keep = os.path.join(self.temp, "moved-off", "box-7")
        put(self.mac.drive, {"bench_clocks.py": b"bench", "box/__init__.py": b"theirs", "lib/extra.mpy": b"x",
                             "notes.txt": b"keep"})
        self.assertEqual(self.go(keep=keep)[3], "PASS")
        self.assertEqual(flash_box.read_tree(keep),
                         {"bench_clocks.py": b"bench", "box/__init__.py": b"theirs", "lib/extra.mpy": b"x",
                          "notes.txt": b"keep"})
        self.assertEqual(self.drive_files(), self.release.files)
        self.assertTrue(any("Move it to" in q for q in self.mac.questions))

    def test_stray_code_stays_and_the_box_stops_on_a_no(self):
        put(self.mac.drive, {"bench_clocks.py": b"bench"})
        self.mac.no_to = ("Move it to",)
        keep = os.path.join(self.temp, "keep")
        self.fails_at("copy files", "bench_clocks.py", keep=keep)
        self.assertEqual(self.drive_files(), {"bench_clocks.py": b"bench"})
        self.assertFalse(os.path.exists(keep))

    def test_nothing_on_the_mac_is_overwritten_by_a_move(self):
        keep = os.path.join(self.temp, "keep")
        put(keep, {"bench_clocks.py": b"older"})
        put(self.mac.drive, {"bench_clocks.py": b"bench"})
        self.fails_at("copy files", "already in", keep=keep)
        self.assertEqual(self.drive_files(), {"bench_clocks.py": b"bench"})
        self.assertEqual(flash_box.read_tree(keep), {"bench_clocks.py": b"older"})

    def test_a_copy_that_does_not_match_leaves_the_drive_alone(self):
        keep = os.path.join(self.temp, "keep")
        put(self.mac.drive, {"box/__init__.py": b"theirs"})
        real = flash_box.read_tree
        wrong = lambda folder: {"__init__.py": b"bad"} if folder.startswith(keep) else real(folder)  # noqa: E731
        with mock.patch.object(flash_box, "read_tree", wrong):
            self.fails_at("copy files", "does not match", keep=keep)
        self.assertEqual(self.drive_files(), {"box/__init__.py": b"theirs"})

    def test_a_stray_changed_during_backup_is_not_deleted(self):
        keep = os.path.join(self.temp, "keep")
        put(self.mac.drive, {"box/__init__.py": b"before"})
        real = flash_box.read_tree

        def change_after_copy(folder):
            result = real(folder)
            if folder.startswith(keep):
                put(self.mac.drive, {"box/__init__.py": b"after"})
            return result

        with mock.patch.object(flash_box, "read_tree", change_after_copy):
            self.fails_at("copy files", "changed on CIRCUITPY", keep=keep)
        self.assertEqual(self.drive_files(), {"box/__init__.py": b"after"})
        self.assertEqual(flash_box.read_tree(keep), {"box/__init__.py": b"before"})

    def test_a_stray_that_turns_up_during_the_copy_is_seen_at_the_read_back(self):
        self.mac.corrupts = "main.py"
        self.fails_at("check files", "main.py")

    def test_a_folder_that_cannot_be_listed_is_not_taken_for_an_empty_one(self):
        real = os.scandir

        def scandir(path):
            if str(path).endswith("sounds"):
                raise OSError(5, "Input/output error")
            return real(path)
        put(self.mac.drive, {"sounds/x.wav": b""})
        with mock.patch("os.scandir", scandir):
            self.fails_at("copy files", "Could not read all of CIRCUITPY")
        self.assertEqual(self.mac.writes, [os.path.join(BOOT, NAME + ".uf2")])

    def test_a_dot_folder_the_mac_will_not_list_does_not_matter(self):
        put(self.mac.drive, {".Trashes/x": b""})
        os.chmod(os.path.join(self.mac.drive, ".Trashes"), 0)
        self.addCleanup(os.chmod, os.path.join(self.mac.drive, ".Trashes"), 0o700)
        self.assertEqual(self.go()[3], "PASS")

    def test_links_on_the_drive_are_never_followed(self):
        outside = os.path.join(self.temp, "outside")
        for link, to in (("lib", outside), ("lib/box", outside), ("code.py", os.path.join(outside, "keep.txt")),
                         ("lib/adafruit_display_text", outside), ("sounds", outside)):
            with self.subTest(link):
                put(outside, {"keep.txt": b"keep", "box/keep.txt": b"keep"})
                self.mac = PretendMac(os.path.join(self.temp, "links-" + link.replace("/", "-")))
                os.makedirs(os.path.dirname(os.path.join(self.mac.drive, link)), exist_ok=True)
                os.symlink(to, os.path.join(self.mac.drive, link))
                self.fails_at("copy files", "is a link")
                self.assertEqual(flash_box.read_tree(outside), {"keep.txt": b"keep", "box/keep.txt": b"keep"})

    def test_a_link_where_the_firmware_goes_is_never_followed(self):
        keep = os.path.join(self.temp, "keep.txt")
        put(self.temp, {"keep.txt": b"keep"})
        os.symlink(keep, os.path.join(self.mac.boot, NAME + ".uf2"))
        self.fails_at("firmware", "is a link")
        with open(keep, "rb") as f:
            self.assertEqual(f.read(), b"keep")

    def test_nothing_is_written_with_two_boxes_plugged_in(self):
        self.mac.state = "boot"
        self.mac.ports = lambda: [BOX_PORT]
        self.fails_at("boot drive", "More than one board")
        self.assertEqual(self.mac.writes, [])

    def test_a_second_box_before_the_file_copy(self):
        real = self.mac.volumes
        self.mac.volumes = lambda: real() + (
            [drive_volume(name="CIRCUITPY 1", path="/Volumes/CIRCUITPY 1")] if self.mac.state == "drive" else [])
        self.fails_at("CIRCUITPY drive", "More than one board")
        self.assertEqual(self.drive_files(), {})

    def test_a_drive_that_is_swapped_mid_copy_gets_nothing_more(self):
        real, count = self.mac.write_file, []

        def write_then_swap(path, data):
            real(path, data)
            count.append(path)
            self.mac.is_drive = lambda volume: 99
        self.mac.write_file = write_then_swap
        self.fails_at("copy files", "went away or changed")
        self.assertEqual(len(count), 1)

    def test_a_board_that_does_not_take_the_firmware(self):
        self.mac.takes_firmware = False
        self.fails_at("firmware", "RP2350 is still there")

    def test_a_board_that_comes_back_on_other_firmware(self):
        self.mac.boot_out = BOOT_OUT.replace("-dirty", "")
        self.fails_at("CIRCUITPY drive", "the box runs")
        self.assertEqual(self.drive_files(), {})

    def test_a_board_that_already_has_another_number(self):
        rows = [dict(zip(flash_box.LOG_COLUMNS, ["2", COMMIT[:12], "t", "PASS", "", "", UID, ""]))]
        failed = self.fails_at("serial number", "already box 2", rows=rows)
        self.assertEqual((self.mac.calls, failed[7]), ([], ""), "a mistyped number burns nothing and claims nothing")
        rows.append(dict(zip(flash_box.LOG_COLUMNS, failed)))
        self.mac.state, self.mac.typed, self.mac.facts_text = "gone", "2", FACTS.replace("313-007", "313-002")
        self.assertEqual(self.go(rows=rows, box=2)[3], "PASS", "the right number works after the wrong one")

    def test_a_file_that_reads_back_wrong(self):
        self.mac.corrupts = "code.py"
        self.fails_at("check files", "code.py")

    def test_a_full_drive(self):
        def full(path, data):
            raise OSError(28, "No space left on device")
        self.mac.write_file = full
        self.fails_at("copy files", "No space left")

    def test_a_second_board_in_serial_mode_does_not_become_the_mounted_box(self):
        self.mac.serial = "FFFF"
        self.fails_at("CIRCUITPY drive", "More than one board")
        self.assertEqual(self.drive_files(), {})

    def test_a_drive_added_during_copy_stops_the_next_write(self):
        real_write, real_ports = self.mac.write_file, self.mac.ports

        def write_then_attach(path, data):
            real_write(path, data)
            self.mac.ports = lambda: [*real_ports(), BOX_PORT._replace(serial="FFFF")]
        self.mac.write_file = write_then_attach
        self.fails_at("copy files", "More than one board")
        self.assertEqual(len(self.mac.writes), 2)  # the UF2 and the first drive file

    def test_remount_must_return_the_drive_with_the_same_chip_number(self):
        def remount(_volume):
            self.mac.serial = "FFFF"
            self.mac.boot_out = BOOT_OUT.replace(UID, "FFFF")
            return True
        self.mac.remount = remount
        self.fails_at("check files", "different box")
        self.assertNotIn("eject", self.mac.calls)

    def test_a_different_box_after_the_replug(self):
        real = self.mac.eject

        def swap(volume):
            self.mac.serial = "FFFF"
            return real(volume)
        self.mac.eject = swap
        self.fails_at("replug", "different box")

    def test_mute_held_by_mistake_on_the_replug(self):
        real = self.mac.sleep

        def in_recovery(seconds):
            real(seconds)
            if self.mac.calls[-1:] == ["eject"] and self.mac.state == "hidden":
                self.mac.state = "drive"
        self.mac.sleep = in_recovery
        self.fails_at("replug", "did not start the normal way")

    def test_each_check_can_fail_the_box(self):
        for step, setup, words in (
                ("firmware check", {"facts_text": FACTS.replace("2048", "4096")}, "4096"),
                ("engine check", {"engine_code": 1}, "box_check.py failed"),
                ("hands check", {"hands_text": hands_output(pad_7="nothing happened")}, "pad 7"),
                ("hands check", {"hands_text": "Traceback"}, "did not finish"),
                ("screen", {"no_to": ("Screen:",)}, "screen"),
                ("headphones", {"no_to": ("Headphones:",)}, "sound")):
            with self.subTest(step):
                self.mac = PretendMac(os.path.join(self.temp, "v" + step + words))
                for name, value in setup.items():
                    setattr(self.mac, name, value)
                self.fails_at(step, words)

    def test_shoulder_keys_are_required_only_when_asked_for(self):
        self.fails_at("hands check", "key SHIFT", shoulder_keys=True)

    def test_ctrl_c_and_the_unforeseen_still_give_a_row(self):
        for problem, words in ((KeyboardInterrupt(), "stopped by you"), (RuntimeError("odd"), "RuntimeError: odd")):
            self.mac = PretendMac(os.path.join(self.temp, words.replace(":", "")))
            self.mac.run_check = mock.Mock(side_effect=problem)
            self.fails_at("engine check", words)


class BoxNumbers(unittest.TestCase):
    def test_the_label_number_or_its_serial(self):
        for typed, number in (("7", 7), (" 19 ", 19), ("313-007", 7), ("313-019", 19), ("313-099", 99)):
            self.assertEqual(flash_box.box_number(typed), number, typed)
        for typed in ("0", "100", "313-000", "313-100", "313-7", "x", "", "٣", "313-0071"):
            self.assertIsNone(flash_box.box_number(typed), typed)


class SerialRows(unittest.TestCase):
    """box_serial.py: what a board's one-time memory says, and what is left to burn."""

    def test_the_error_correction_matches_picotool(self):
        # worked out with the C function in picotool 2.3.0 (main.cpp, otp_calculate_ecc)
        for value, stored in ECC_FROM_PICOTOOL.items():
            self.assertEqual(box_serial.ecc(value), stored, hex(value))

    def test_the_rows_of_a_real_chip(self):
        # read from box 1 on Nov 25 2026: its chip number, with the factory's error correction
        dump = bytearray(box_serial.DUMP_BYTES)
        dump[:16] = bytes.fromhex("39851000 34012800 70bb0e00 5fcb1600")
        self.assertEqual(box_serial.chip_id(dump), "CB5FBB7001348539")

    def test_the_rows_burned_are_the_five_in_user_page_48_and_no_others(self):
        self.assertEqual(list(box_serial.BURN_ROWS), [0xC00, 0xC01, 0xC02, 0xC03, 0xC04])

    def test_a_blank_board_needs_all_of_it_and_a_done_board_none(self):
        self.assertEqual([row for row, _ in box_serial.missing(make_otp(), "313-007")], list(box_serial.BURN_ROWS))
        self.assertEqual(box_serial.missing(make_otp(rows=burned("313-007")), "313-007"), [])
        self.assertIsNone(box_serial.held(make_otp()))
        self.assertEqual(box_serial.held(make_otp(rows=burned("313-007"))), "313-007")

    def test_a_burn_that_was_cut_off_needs_only_the_rest(self):
        left = box_serial.missing(make_otp(rows=burned("313-007", 2)), "313-007")
        self.assertEqual([row for row, _ in left], [0xC02, 0xC03, 0xC04])
        self.assertIsNone(box_serial.held(make_otp(rows=burned("313-007", 4))))

    def test_anything_else_in_a_row_is_wrong(self):
        good = burned("313-007")
        for at, change in ((0, 1 << 22), (3, 1), (4, 1 << 18)):
            rows = [(row, value ^ change if n == at else value) for n, (row, value) in enumerate(good)]
            with self.assertRaises(box_serial.Wrong):
                box_serial.missing(make_otp(rows=rows), "313-007")
        with self.assertRaises(box_serial.Wrong):
            box_serial.missing(make_otp(rows=burned("313-008")), "313-007")

    def test_the_chips_own_number_must_read_cleanly(self):
        self.assertEqual(box_serial.chip_id(make_otp()), UID)
        for bad in (bytes(box_serial.DUMP_BYTES), make_otp(rows=[(2, 0x123456)]), bytes(100)):
            with self.assertRaises(box_serial.Wrong):
                box_serial.chip_id(bad)


class BurningOneBox(OneBoxCase):
    def test_a_board_with_the_right_serial_is_not_asked_and_not_burned(self):
        self.mac.otp = make_otp(rows=burned("313-007"))
        self.assertEqual(self.go()[3:8], ["PASS", "", "", UID, "313-007"])
        self.assertFalse(any("burn it" in q for q in self.mac.questions))
        self.assertFalse(any(call.startswith("burn") for call in self.mac.calls))

    def test_the_number_must_be_typed_again(self):
        for typed in ("", "y", "8", "07"):
            with self.subTest(typed):
                self.mac = PretendMac(os.path.join(self.temp, "typed" + typed))
                self.mac.typed = typed
                row = self.fails_at("serial number", "not confirmed")
                self.assertEqual((self.mac.calls, self.mac.writes, row[7]), ([], [], ""))
                self.assertEqual(self.mac.otp, make_otp())

    def test_a_board_that_is_another_number_for_good(self):
        self.mac.otp = make_otp(rows=burned("313-003"))
        row = self.fails_at("serial number", "This board is 313-003 for good")
        self.assertEqual((self.mac.calls, self.mac.writes), ([], []))
        self.assertEqual(row[6:8], [UID, "313-003"])
        self.assertIn("Use number 3", "\n".join(self.mac.said))

    def test_a_number_burned_into_another_board_is_refused_even_if_that_box_failed(self):
        row = flash_box.log_row(7, COMMIT, TheLog.WHEN, ("headphones", "no sound"), "FFFF", "313-007")
        self.fails_at("serial number", "already burned into another board (FFFF)",
                      rows=[dict(zip(flash_box.LOG_COLUMNS, row))])
        self.assertEqual(self.mac.calls, [])

    def test_rows_that_hold_something_else_put_the_box_aside(self):
        self.mac.otp = make_otp(rows=[(0xC02, 0x000001)])
        self.fails_at("serial number", "0xc02")
        self.assertEqual((self.mac.calls, self.mac.writes), ([], []))

    def test_a_burn_that_stops_half_way_claims_its_number_and_is_finished_next_time(self):
        real, count = self.mac.burn_row, []

        def stops(*args):
            if len(count) == 2:
                raise OSError("picotool said: cable")
            count.append(args)
            real(*args)
        self.mac.burn_row = stops
        row = self.fails_at("serial number", "not all burned. picotool said: cable")
        self.assertEqual(row[6:8], [UID, "313-007"])
        self.assertEqual(self.mac.writes, [])
        self.mac.burn_row, self.mac.calls = real, []
        self.assertEqual(self.go(rows=[dict(zip(flash_box.LOG_COLUMNS, row))])[3], "PASS")
        self.assertEqual(self.mac.calls[:4], BURNS[2:] + ["remount"])

    def test_a_row_is_in_the_log_before_the_first_burn(self):
        self.go()
        row = ["7", COMMIT[:12], "2026-11-28T09:30:00+00:00", "BURNING", "serial number", "burning", UID, "313-007"]
        self.assertEqual([(got[:8], calls) for got, calls in self.recorded], [(row, [])],
                         "written before anything was burned")
        rows = [dict(zip(flash_box.LOG_COLUMNS, row))]
        self.assertEqual(flash_box.serial_taken(rows, "313-007", "FFFF"), UID)
        self.assertFalse(flash_box.already_passed(rows, 7))

    def test_nothing_is_burned_if_the_log_cannot_be_written(self):
        self.record = mock.Mock(side_effect=OSError("disk full"))
        row = self.fails_at("serial number", "disk full")
        self.assertEqual((self.mac.calls, self.mac.otp, row[7]), ([], make_otp(), ""))

    def test_a_cut_off_burn_is_never_finished_with_another_number(self):
        # 313-007 and 313-008 share their first rows: nothing in the chip says which one was begun, only the log
        self.mac.otp = make_otp(rows=burned("313-008", 3))
        row = flash_box.log_row(8, COMMIT, TheLog.WHEN, ("serial number", "burning"), UID, "313-008")
        self.fails_at("serial number", "This board is 313-008 for good", rows=[dict(zip(flash_box.LOG_COLUMNS, row))])
        self.assertEqual(self.mac.calls, [])

    def test_the_rows_burned_are_those_missing_after_the_number_is_typed(self):
        real = self.mac.ask

        def more(question):
            if "Type the box number again" in question:
                self.mac.otp = make_otp(rows=burned("313-007", 2))
            return real(question)
        self.mac.ask = more
        self.assertEqual(self.go()[3], "PASS")
        self.assertEqual(self.mac.calls[:4], BURNS[2:] + ["remount"])

    def test_a_row_that_burns_wrong_is_seen_at_the_read_back(self):
        def wrong(chip, row, value):
            self.mac.otp[4 * row] = 0xFF
        self.mac.burn_row = wrong
        row = self.fails_at("serial number", "did not burn right")
        self.assertEqual(row[7], "313-007")

    def test_a_burn_that_does_nothing_is_seen_at_the_read_back(self):
        self.mac.burn_row = lambda *args: None
        self.fails_at("serial number", "not all burned")

    def test_a_cable_pulled_after_the_burn_still_claims_the_number(self):
        reads, real = [], self.mac.read_otp

        def read():
            reads.append(1)
            if len(reads) == 3:
                raise OSError("gone")
            return real()
        self.mac.read_otp = read
        self.assertEqual(self.fails_at("serial number", "could not be read")[6:8], [UID, "313-007"])

    def test_a_box_swapped_while_waiting_for_the_number_is_not_burned(self):
        real = self.mac.ask

        def swap(question):
            if "Type the box number again" in question:
                self.mac.otp = make_otp("FFFF000011112222")
            return real(question)
        self.mac.ask = swap
        row = self.fails_at("serial number", "changed while waiting")
        self.assertEqual((self.mac.calls, row[7]), ([], ""))

    def test_a_different_board_in_boot_mode_than_the_one_that_was_running(self):
        self.mac.state, self.mac.otp = "hidden", make_otp("FFFF000011112222")
        self.fails_at("serial number", "different box is in boot mode")
        self.assertEqual(self.mac.calls, ["reboot"])

    def test_the_drive_that_comes_back_must_be_the_burned_chip(self):
        self.mac.otp = make_otp("FFFF000011112222")
        row = self.fails_at("CIRCUITPY drive", "different box")
        self.assertEqual(row[6:8], ["FFFF000011112222", "313-007"], "the row names the chip that was burned")
        self.assertEqual(self.drive_files(), {})

    def test_the_running_box_must_say_its_serial(self):
        for says in ("None", "313-008"):
            self.mac = PretendMac(os.path.join(self.temp, "says" + says))
            self.mac.facts_text = FACTS.replace("313-007", says)
            self.fails_at("firmware check", "serial number is %s, not 313-007" % says)

    def test_no_serial_burns_and_reads_nothing(self):
        self.mac.read_otp = mock.Mock(side_effect=AssertionError("read"))
        self.mac.facts_text = FACTS.replace("313-007", "None")
        row = self.go(with_serial=False)
        self.assertEqual(row[3:8], ["PASS", "", "", UID, ""])


class Waiting(unittest.TestCase):
    def test_a_moment_of_two_drives_is_ridden_out_and_a_long_one_is_not(self):
        mac = PretendMac.__new__(PretendMac)
        mac.clock = 0.0

        def look():
            if mac.clock < mac.until:
                raise Stop("two", "unplug one")
            return "found"
        mac.until = 3
        self.assertEqual(flash_box.wait_for(mac, look, 60), "found")
        mac.clock, mac.until = 0.0, 1000
        with self.assertRaises(Stop):
            flash_box.wait_for(mac, look, 60)
        self.assertLess(mac.clock, 10)

    def test_the_time_runs_out(self):
        mac = PretendMac.__new__(PretendMac)
        mac.clock = 0.0
        self.assertIsNone(flash_box.wait_for(mac, lambda: None, 5))


class TheCommand(TempCase):
    def test_board_is_detected_from_boot_out_when_two_images_exist(self):
        plus = NAME + "-waveshare_rp2350_plus"
        wifi = NAME + "-raspberry_pi_pico2_w"
        os.remove(os.path.join(self.releases, NAME + ".uf2"))
        os.remove(os.path.join(self.releases, NAME + ".txt"))
        for stem, board in ((plus, flash_box.BOARD), (wifi, flash_box.PICO2W)):
            text = manifest_text().replace(NAME + ".uf2", stem + ".uf2")
            text = text.replace("board waveshare_rp2350_plus,", "board %s," % board)
            put(self.releases, {stem + ".uf2": UF2, stem + ".txt": text.encode()})
        self.mac.state = "drive"
        self.mac.boot_out = BOOT_OUT.replace(flash_box.BOARD, flash_box.PICO2W)
        self.assertEqual(self.main("--dry-run"), 0)
        self.assertIn("Board image: " + flash_box.PICO2W, "\n".join(self.mac.said))

    def test_bare_and_check_only_dry_runs_show_their_paths(self):
        self.assertEqual(self.main("--dry-run", "--bare", "--board", "pico2"), 0)
        self.assertIn("FLASHED-UNCHECKED", "\n".join(self.mac.said))
        self.assertEqual(self.main("--dry-run", "--check-only"), 0)
        self.assertIn("record the check in that serial's row", "\n".join(self.mac.said))
        self.assertFalse(os.path.exists(self.log))

    def test_check_only_updates_the_flashing_row(self):
        flash_box.start_log(self.log)
        flashed = flash_box.log_row(7, COMMIT, TheLog.WHEN, None, UID, "313-007",
                                    flash_box.BOARD, flash_box.sha256(UF2), "FLASHED-UNCHECKED")
        flash_box.add_row(self.log, flashed)
        self.mac.state = "hidden"
        answers = iter(["7", ""])
        self.mac.ask = lambda question: next(answers) if "Box number" in question else "y"
        self.assertEqual(self.main("--check-only"), 0)
        rows = flash_box.read_log(self.log)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["result"], "PASS")
        self.assertEqual(rows[0]["board"], flash_box.BOARD)
        self.assertEqual(self.mac.calls, ["engine", "hands"])

    def test_check_only_failure_can_be_retried_without_reflashing(self):
        flash_box.start_log(self.log)
        flash_box.add_row(self.log, flash_box.log_row(7, COMMIT, TheLog.WHEN, None, UID, "313-007",
                                                      flash_box.BOARD, flash_box.sha256(UF2), "FLASHED-UNCHECKED"))
        self.mac.state = "hidden"
        self.mac.engine_code = 1
        answers = iter(["7", ""])
        self.mac.ask = lambda question: next(answers) if "Box number" in question else "y"
        self.assertEqual(self.main("--check-only"), 1)
        rows = flash_box.read_log(self.log)
        self.assertEqual((len(rows), rows[0]["result"], rows[0]["step"]), (1, "FLASHED-UNCHECKED", "engine check"))
        self.mac.engine_code = 0
        answers = iter(["7", ""])
        self.assertEqual(self.main("--check-only"), 0)
        self.assertEqual([row["result"] for row in flash_box.read_log(self.log)], ["PASS"])

    def test_known_wrong_board_is_refused_before_reset_or_writes(self):
        self.mac.state = "drive"
        self.mac.boot_out = BOOT_OUT.replace(flash_box.BOARD, flash_box.PICO2W)
        answers = iter(["7", ""])
        self.mac.ask = lambda question: next(answers) if "Box number" in question else "y"
        self.assertEqual(self.main("--bare", "--board", "pico2"), 1)
        self.assertEqual((self.mac.calls, self.mac.writes), ([], []))
        self.assertIn("Choose the matching --board", "\n".join(self.mac.said))

    def setUp(self):
        super().setUp()
        self.mac = PretendMac(os.path.join(self.temp, "volumes"))
        self.log = os.path.join(self.temp, "log.csv")

    def main(self, *more):
        return flash_box.main([self.releases, self.lib, "--log", self.log, *more], self.mac)

    def everything(self):
        return flash_box.read_tree(self.temp)

    def test_a_dry_run_changes_nothing_whatever_is_plugged_in(self):
        for state in ("gone", "boot", "drive", "hidden"):
            self.mac.state = state
            before = self.everything()
            self.assertEqual(self.main("--dry-run"), 0)
            self.assertEqual(self.everything(), before)
            self.assertEqual((self.mac.writes, self.mac.calls, self.mac.questions), ([], [], []))
        self.assertIn("DRY RUN", "\n".join(self.mac.said))

    def test_a_dry_run_says_when_it_would_refuse(self):
        self.mac.state = "boot"
        self.mac.ports = lambda: [BOX_PORT]
        self.assertEqual(self.main("--dry-run"), 1)
        self.assertIn("WOULD REFUSE", "\n".join(self.mac.said))

    def test_a_dry_run_needs_no_pyserial(self):
        self.mac.ports = mock.Mock(side_effect=ImportError)
        self.assertEqual(self.main("--dry-run"), 0)
        self.assertEqual(self.main(), 1)

    def test_no_picotool_stops_before_any_box_unless_serials_are_off(self):
        self.mac.picotools = False
        self.assertEqual(self.main(), 1)
        self.assertIn("picotool is not installed", "\n".join(self.mac.said))
        self.assertFalse(os.path.exists(self.log))
        self.assertEqual(self.main("--no-serial"), 0)

    def test_the_dry_run_says_whether_serials_are_burned(self):
        self.main("--dry-run")
        self.assertIn("into the chip for good", "\n".join(self.mac.said))
        self.main("--dry-run", "--no-serial")
        self.assertIn("leave the chip's serial number alone", "\n".join(self.mac.said))

    def test_a_log_from_before_serials_is_refused(self):
        put(self.temp, {"log.csv": b"box,commit,time,result,step,note,board_id\n"})
        self.assertEqual(self.main(), 1)
        self.assertIn("not a box log from this version", "\n".join(self.mac.said))

    def test_a_bad_release_stops_before_anything_else(self):
        put(self.releases, {NAME + ".uf2": b"bad"})
        self.mac.volumes = mock.Mock(side_effect=AssertionError("looked at drives"))
        self.assertEqual(self.main(), 1)
        self.assertFalse(os.path.exists(self.log))

    def test_two_boxes_one_after_the_other(self):
        numbers = iter(["x", "1", "2", ""])
        real = self.mac.ask

        def ask(question):
            if "Box number" in question:
                self.mac.state, self.mac.old_boot_py = "gone", False
                return next(numbers)
            return real(question)
        self.mac.ask = ask
        passed = flash_box.do_box

        def each(mac, release, box, *rest):
            uid = "%016X" % box
            mac.serial, mac.boot_out = uid, BOOT_OUT.replace(UID, uid)
            mac.otp, mac.typed = make_otp(uid), str(box)
            mac.facts_text = FACTS.replace("313-007", "313-%03d" % box)
            return passed(mac, release, box, *rest)
        with mock.patch.object(flash_box, "do_box", each):
            self.assertEqual(self.main(), 0)
        self.assertEqual([(r["box"], r["result"], r["serial"]) for r in flash_box.read_log(self.log)],
                         [("1", "BURNING", "313-001"), ("1", "PASS", "313-001"),
                          ("2", "BURNING", "313-002"), ("2", "PASS", "313-002")])

    def test_a_log_append_failure_stops_the_batch(self):
        self.mac.ask = mock.Mock(side_effect=["1", EOFError()])
        row = flash_box.log_row(1, COMMIT, TheLog.WHEN, None, UID)
        with mock.patch.object(flash_box, "do_box", return_value=row), mock.patch.object(
                flash_box, "add_row", side_effect=OSError("disk full")):
            self.assertEqual(self.main(), 1)
        self.assertEqual(self.mac.ask.call_count, 1)
        self.assertIn("Write this down", "\n".join(self.mac.said))

    def test_a_box_that_passed_is_done_again_only_on_a_yes(self):
        flash_box.start_log(self.log)
        flash_box.add_row(self.log, flash_box.log_row(1, COMMIT, TheLog.WHEN, None, UID))
        numbers = iter(["1", ""])
        self.mac.ask = lambda question: next(numbers) if "Box number" in question else "n"
        self.assertEqual(self.main(), 0)
        self.assertEqual(self.mac.writes, [])
        self.assertEqual(len(flash_box.read_log(self.log)), 1)


class TheRealMac(TempCase):
    """The parts of Mac that can run without a box."""

    def test_firmware_is_written_whole(self):
        path = os.path.join(self.temp, "x.uf2")
        data = bytes(range(256)) * 600
        flash_box.Mac().write_firmware(path, data)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), data)

    def test_an_error_at_the_end_of_the_firmware_is_left_to_the_board_to_settle(self):
        class Leaves(io.BytesIO):
            def __init__(self, fail_at):
                super().__init__()
                self.fail_at, self.count = fail_at, 0

            def write(self, piece):
                self.count += 1
                if self.count == self.fail_at:
                    raise OSError("device not configured")
                return len(piece)

            def fileno(self):
                raise OSError("gone")
        data = b"x" * (65536 * 2 + 10)
        with mock.patch("builtins.open", lambda *a, **k: Leaves(3)):
            flash_box.Mac().write_firmware("x", data)
        with mock.patch("builtins.open", lambda *a, **k: Leaves(2)), self.assertRaises(OSError):
            flash_box.Mac().write_firmware("x", data)

    def test_picotool_reads_everything_and_burns_one_row_of_one_chip(self):
        ran = []

        def run(command, **_):
            ran.append(command)
            if "dump" in command:
                with open(command[-1], "wb") as f:
                    f.write(b"dump")
            else:
                with open(command[6], "rb") as f:
                    self.assertEqual(f.read(), b"\x34\x12")
            return mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(flash_box.subprocess, "run", run):
            self.assertEqual(flash_box.Mac().read_otp(), b"dump")
            flash_box.Mac().burn_row(UID, 0xC01, 0x1234)
        self.assertEqual(ran[0][:5], ["picotool", "otp", "dump", "-r", "--output"])
        self.assertEqual(ran[1][:6], ["picotool", "otp", "load", "-e", "-s", "0xc01"])
        self.assertEqual(ran[1][7:], ["-t", "bin", "--ser", UID])
        for command in ran:
            self.assertFalse({"-f", "-F", "--force", "--force-no-reboot"} & set(command))

    def test_no_other_row_can_be_burned(self):
        with mock.patch.object(flash_box.subprocess, "run", side_effect=AssertionError("ran")):
            for row, value in ((0xBFF, 1), (0xC05, 1), (0x40, 1), (0xF80, 1), (0xC00, 0), (0xC00, 0x10000)):
                with self.assertRaises(ValueError):
                    flash_box.Mac().burn_row(UID, row, value)

    def test_picotool_failing_is_an_error_with_its_words(self):
        done = mock.Mock(returncode=249, stdout="", stderr="No accessible RP-series\ndevices")
        with mock.patch.object(flash_box.subprocess, "run", return_value=done), \
                self.assertRaisesRegex(OSError, "picotool said: No accessible RP-series devices"):
            flash_box.Mac().read_otp()

    def test_files_are_not_read_or_written_through_a_link(self):
        put(self.temp, {"keep.txt": b"keep"})
        link = os.path.join(self.temp, "link")
        os.symlink(os.path.join(self.temp, "keep.txt"), link)
        self.assertIsNone(flash_box.on_drive(link))
        for write in (flash_box.Mac().write_file, flash_box.Mac().write_firmware):
            with self.assertRaises(OSError):
                write(link, b"new")
        with open(os.path.join(self.temp, "keep.txt"), "rb") as f:
            self.assertEqual(f.read(), b"keep")

    def test_a_folder_is_not_a_drive(self):
        put(os.path.join(self.temp, DRIVE), {"boot_out.txt": BOOT_OUT.encode()})
        self.assertIsNone(flash_box.Mac().is_drive(drive_volume(path=os.path.join(self.temp, DRIVE))))
        self.assertIsNone(flash_box.Mac().is_drive(drive_volume(path="/nowhere/CIRCUITPY")))

    def test_the_checks_are_run_in_their_own_program_and_read_as_they_come(self):
        class Run:
            stdout, returncode = iter(["PASS  a\n", "1 checks, 0 failed\n"]), 0

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False
        with mock.patch.object(flash_box.subprocess, "Popen", return_value=Run()) as popen, \
                contextlib.redirect_stdout(io.StringIO()) as shown:
            code, printed = flash_box.Mac().run_check("/dev/x", True)
        self.assertEqual((code, printed), (0, "PASS  a\n1 checks, 0 failed\n"))
        self.assertIn("    PASS  a", shown.getvalue())
        command = popen.call_args[0][0]
        self.assertTrue(command[2].endswith("box_check.py"))
        self.assertEqual(command[3:], ["--hands", "/dev/x"])


if __name__ == "__main__":
    unittest.main()
