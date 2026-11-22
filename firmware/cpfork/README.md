# Research firmware for the 313 Box

Stock CircuitPython for the first board (`waveshare_rp2350_plus`, tag 10.3.2), plus small patches used by the C
engine research track (`docs/research-c-engine.md`). Event boxes run the stock download, not this.

| Patch | What it adds | Why |
|---|---|---|
| `0001-i2sout-underrun-counter.patch` | `audiobusio.I2SOut.underruns`: how many times the output ran out of audio | Counts dropouts without anyone listening (`docs/research-phase2.md`) |

Build: `firmware/cpfork/build.sh`. Flash: the steps in `docs/research-phase1.md`. Going back: flash the stock file
from downloads.circuitpython.org the same way.

The patches change files inside CircuitPython, which is MIT licensed. Keep them small and readable, and say in each
one what it is for.
