# Research firmware for the 313 Box

CircuitPython 10.3.2 for the Waveshare RP2350-Plus with the patches in this folder applied. The frozen build
(`FREEZE=1`, below) is the event firmware: it was picked after on-box tests (no dropouts in real use, tighter in 3 of
3 blind listening rounds). `lib/box/hw.py` uses 23 ms sound blocks (a 2048-byte mixer) when it finds both the
`dma_refill_recoveries` counter on the audio output and its own code frozen in flash (`__file__` is `box/hw.py`),
and 46 ms (4096 bytes) on anything else. `audiobudget.mix_bytes` makes that choice.

| Patch | What it adds |
|---|---|
| `0001-i2sout-underrun-counter.patch` | `audiobusio.I2SOut.dma_refill_recoveries` counts idle DMA refill recoveries during playback. See [the Phase 2 measurements](../../docs/research-phase2.md). |
| `0002-bigger-gc-work-list.patch` | The garbage collector's work list goes from 128 to 1024 entries, so one long list in team code no longer doubles a collection. See [Phase 3a](../../docs/research-phase3a.md). |

Run `firmware/cpfork/build.sh [work-folder]` with Git, Make, Python 3, and the Arm GNU toolchain installed.
The default checkout is `circuitpython-313` beside this repository. The first build downloads dependencies.
The script prints the UF2 path when the build succeeds. Use the [Phase 1 steps](../../docs/research-phase1.md#how-to-flash-it)
to flash a bench box and to restore stock firmware.

`FREEZE=1 firmware/cpfork/build.sh [work-folder]` also puts a copy of `firmware/CIRCUITPY/lib/box` into the firmware, in
flash. Objects created at runtime still use heap memory. It builds in its own folder (`build-waveshare_rp2350_plus-frozen`),
because `make` does not rebuild old objects when the compile flags change.
The script stages Python sources for each build, so removed modules are also removed from the next image. A box running this build loads `box`
from flash, not from `/lib/box`: edits to the files on the box have no effect until you flash a new build. `sys.path`
lists `.frozen` and `box.__file__` is `box/__init__.py` when it works. The frozen code adds about 100 KB, so on 10.3.2
the firmware uses 97% of its flash. See [Phase 3a](../../docs/research-phase3a.md).

## Event release

`firmware/cpfork/release.sh [-n] <git-ref> [work-folder] [out-folder]` builds the event firmware from one commit:
it exports `firmware/` at that commit with `git archive`, runs that commit's `build.sh` with `FREEZE=1`, checks the
build froze `box/hw.py`, and writes to `firmware/cpfork/releases/` (ignored by Git):

- `313box-<sha>-cp10.3.2-<board>.uf2`, the firmware for each board (`<sha>` is the first 12 characters of the commit)
- `313box-<sha>-cp10.3.2-<board>.txt`, the manifest: the UF2's sha256, the commit, CircuitPython tag and revision, each
  patch's sha256, and each drive file's sha256
- `313box-<sha>-CIRCUITPY/`, the files from `firmware/CIRCUITPY` that are not frozen (everything but `lib/box`)

Older single-board commits keep their original names without a board suffix.

`-n` prints the steps and builds nothing. Your uncommitted edits never reach a release, so commit first. It needs no
network beyond what `build.sh` needs. Flashing the boxes: [docs/flashing.md](../../docs/flashing.md).

### One file per board: `full_uf2.py`

`python3 firmware/cpfork/full_uf2.py <release-dir> <saved-lib> [out-dir]` turns each board UF2 into
`313box-<sha>-cp10.3.2-<board>-full.uf2`: the firmware blocks unchanged, then a ready CIRCUITPY drive with the drive
files, the saved `lib` and the marker files CircuitPython puts on a new drive. One copy (or one press on the flash
page, `app/flash.html`) then flashes a whole box. It also writes a `.json` per board and `index.json` for the page.
It runs the same release checks as `flash_box.py` first.

The drive starts at `CIRCUITPY_FIRMWARE_SIZE + 4 KiB` (1 MiB on the Plus build, 1540 KiB on the Pico 2 W build) and
runs to the end of the 4 MiB flash. It is laid out the way CircuitPython formats a blank drive on the board: no MBR, one
FAT12 volume from sector 0 over the whole drive, 2 sectors per cluster, hidden sectors 1. The Plus boot sector matches a
dump from a real board byte for byte except the volume serial (`firmware/tests/test_full_uf2.py`). A host build of
`f_mkfs` writes an MBR instead, and the board rejects that and formats the drive, so measure on a board, not on the host. Only the 4 KiB sectors the drive uses are in the UF2, and the NVM
sector is never written.

To prove an image mounts with CircuitPython's own FatFs code, without a board, build `fatfs_check/` against the fork:

```sh
CP=../circuitpython-313
cc -O1 -w -I firmware/cpfork/fatfs_check -I $CP/lib/oofatfs -DFFCONF_H='"ffconf.h"' \
   firmware/cpfork/fatfs_check/fatfs_check.c $CP/lib/oofatfs/ff.c $CP/lib/oofatfs/ffunicode.c -o /tmp/fatfs_check
/tmp/fatfs_check drive.img 3145728 /tmp/drive-out    # drive.img: the drive bytes from the -full.uf2
```

It must print `f_mount: 0 (FR_OK, mounts as it is)` and copy out every file. Compare `/tmp/drive-out` with the
release folder and the saved `lib` (`diff -r`), allowing for the expected filesystem marker files. Use 2617344
as the second number for the Pico 2 W image.

## Build checkout

The script needs a dedicated checkout at the pinned CircuitPython revision. It stages the research patches
there and reuses them on the next build. When a patch in this folder changes, the next run goes back to the pinned
revision and stages the new patches. It stops if the checkout contains any other tracked edits. Use a fresh work
folder if you built with the earlier script.

The patched CircuitPython files are MIT licensed.
