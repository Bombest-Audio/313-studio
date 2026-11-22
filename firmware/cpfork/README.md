# Research firmware for the 313 Box

CircuitPython 10.3.2 for the Waveshare RP2350-Plus with the patches in this folder applied. Event boxes use
the stock download.

| Patch | What it adds |
|---|---|
| `0001-i2sout-underrun-counter.patch` | `audiobusio.I2SOut.dma_refill_recoveries` counts idle DMA refill recoveries during playback. See [the Phase 2 measurements](../../docs/research-phase2.md). |
| `0002-bigger-gc-work-list.patch` | The garbage collector's work list goes from 128 to 1024 entries, so one long list in team code no longer doubles a collection. See [Phase 3a](../../docs/research-phase3a.md). |

Run `firmware/cpfork/build.sh [work-folder]` with Git, Make, Python 3, and the Arm GNU toolchain installed.
The default checkout is `circuitpython-313` beside this repository. The first build downloads dependencies.
The script prints the UF2 path when the build succeeds. Use the [Phase 1 steps](../../docs/research-phase1.md#how-to-flash-it)
to flash a bench box and to restore stock firmware.

The script needs a dedicated checkout at the pinned CircuitPython revision. It stages the research patches
there and reuses them on the next build. When a patch in this folder changes, the next run goes back to the pinned
revision and stages the new patches. It stops if the checkout contains any other tracked edits. Use a fresh work
folder if you built with the earlier script.

The patched CircuitPython files are MIT licensed.
