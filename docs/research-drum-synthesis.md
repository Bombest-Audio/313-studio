# Drum synthesis research (Nov 26)

This page sums up a research pass on why the PR 72 kit sounds wrong and what can replace it. It is for the
maintainer, not for students. The full output, with every source note and verifier result, is in
`docs/research/drum-synthesis-2026-11-26.json`. The Mac-side renderer that turns these options into sounds is
`firmware/tools/drumlab/`.

Paths below that start with `__init__.c`, `LFO.c`, `Biquad.c` or `Mixer.c` are in the CircuitPython 10.3.2 fork
(`circuitpython-313/shared-module/...`). `sound.py` and `engine.py` line numbers are from PR 72's head (50517e3,
`feature/noise-pads-and-pad-names`).

Nothing on this page has been checked by ear yet. Most numbers come from reading the C source, from disassembly,
or from CPython replicas of synthio's integer maths. Where a number was measured, it says so.

## Why the current kit sounds wrong

PR 72 builds one or two synthio Notes per hit. Each Note uses a 512-sample table or a looped 1,024-sample noise
table, a linear Envelope, a straight-line drop LFO on `bend`, and one Biquad (`sound.py:13-130`). Three problems
explain most of what is wrong.

**Everything moves at block rate.** synthio steps envelopes, amplitude, bend, LFOs and filter coefficients once per
256-sample block. At 22,050 Hz that is 11.6 ms (`__init__.h:11`, `__init__.c:342-413`). So:

- The kick's 45 ms drop plays as about 4 pitch steps (112, 84, 63, then 49 Hz). Its 149 Hz start never sounds.
- A 25 ms rim plays as 3 blocks at levels 1.0, 0.54 and 0.07.
- A 50 ms hat is five flat steps. Every decay is linear.

**Release equals decay.** `sound.envelope()` sets `sustain_level=0` and `release_time=decay_time` (`sound.py:56-59`).
With sustain at 0, synthio takes the release slope from the attack level (`__init__.c:94-98`), so the release slope
is the decay slope. The engine releases the old notes on a re-hit or a choke (`engine.py:220-225`, `254-261`), but
that shortens nothing. A test pins this behaviour today (`firmware/tests/test_three_boxes.py:598-606`). Open hats
do not stop when the closed hat plays, and rolls on one pad smear into each other.

**The noise repeats every 28.7 ms.** PR 72 reads a 1,024-entry random table at a stride of 1.618 samples
(`sound.py:16-18`, `40-48`, `100-102`). A replica of synthio's 16.16 DDS (`__init__.c:237-246`) gives a correlation
of 0.82 at a lag of 633 samples (28.7 ms) and 0.64 at 1,266. Every noise sound carries a 34.8 Hz period. Each hit
also restarts the table at index 0 (`__init__.c:504`, `518`), so every hit is the same frozen burst. The browser
preview uses a 1 s random buffer (`virtualBox.ts:174`, `188-189`), so it cannot show the problem.

Two smaller faults add to it. Two full-level notes cross synthio's mix-down knee at +-28,000, which acts as a
limiter (`__init__.c:17-19`, `165-172`). And the kit's 9.9 kHz band top plays near 9.5 kHz (see the filter limits
below).

## What synthio can and cannot do

All of this is stock synthio in the fork. The event firmware needs no C change for any of it.

**ONE-SHOT.** synthio has no one-shot flag. Build one as content plus a tail of zeros, with
`waveform_loop_start` and `waveform_loop_end` set on the tail. Set `frequency = 22050 / Z` for a tail of Z samples.
The DDS rate is set by the loop length (`__init__.c:209`), so this plays exactly one table sample per output sample.
It plays the content once, then loops silence. The DDS adds its step before it reads (`__init__.c:238-245`), so
index 0 is never played. drumlab puts exact zeros at the start of every table (`common.LEAD_ZEROS`).

**HEAD+LOOP.** `[0 | head | one exact loop of L samples]`, with `loop_start` at the end of the head and
`frequency = 22050 / L`. The attack is sample-accurate, and the tone carries on without a seam. The loop must hold
whole cycles of every partial in it, or the phase jumps once per pass.

**The 16,384 cap.** Waveforms and ring waveforms must be typecode `'h'`, 2 to 16,384 samples
(`shared-bindings/synthio/__init__.h:12`). That is 0.743 s at 22,050 Hz. A longer sound needs HEAD+LOOP with a live
tail.

**Ring noise.** `ring_waveform` is multiplied in per sample, before the Biquad. Its phase runs free and is never
reset on a press (`__init__.c:257`, `276` against `504`, `518`). So:

- White noise times a second white noise table does not repeat. The replica drops the worst correlation from 0.82
  to about 0.05.
- An envelope table as the main waveform, times noise as the ring, gives a sample-exact envelope on noise that is
  different on every hit. The main phase resets on every press, the ring phase does not.
- The main waveform must be 4 samples or longer, or the ring is skipped (`__init__.c:249-254`).
- Ring noise is about 5 dB quieter than plain noise. Raise the volume to match.

**Channels.** 24 per Synthesizer. A press takes a free channel, else the quietest released note, else it is dropped
silently. A busy beat (kick, snare, hats, a 3-tom fill, a crash) peaks at 10-12 sounding voices. Presses are only
dropped when all 24 channels hold notes that were never released.

**Biquad limits.** One Biquad per Note, RBJ formulas, Q15 coefficients and a 32-bit accumulator (`Biquad.c:201`).
It filters the raw table before amplitude and envelope (`__init__.c:376-388`). So:

- Two filters on one note are not possible. Bake any fixed band shape into the table.
- The sin/cos polynomial is fitted up to fs/4. The centre error is static: about 5 cents flat at 8 kHz, 20 at
  9 kHz, and 64 at 9.9 kHz, which plays near 9.54 kHz. No band can sit above about 9.7 kHz. drumlab caps filters at
  9,700 Hz (`common.MAX_FILTER_HZ`).
- BAND_PASS peaks at 0 dB. LP and HP with Q above 0.707, peaking and shelves go above unity, so keep Q at 1 or
  below on full-scale tables. Gain above 1 clips at 16 bits, and gain above 2 can wrap the accumulator.
- Low bands can lock up. With zero input the output can hold a DC value of up to about 2,000 LSB at 55 Hz, at any
  Q, from asymmetric rounding. It only happens once the table goes silent, and it ends when the envelope frees the
  channel.

**The 23 ms note grid.** The event firmware uses a 2,048-byte mixer, so notes start on 512-sample (23.2 ms)
boundaries, and press to sound is 23 to 46 ms (`lib/box/audiobudget.py:21-27`). The research brief said 46 ms;
that is the stock 4,096-byte mixer. The low-memory fallback is 1,024 bytes, 11.6 ms (`hw.py:33`). A clap's 10 ms
burst spacing therefore has to live inside a table.

**Repitching.** Table reads are nearest-sample. Repitching a recorded table by a ratio other than 1 adds error of
about -36 dB at 200 Hz content and -16 dB at 2 kHz. Integer ratios read exact samples but alias. Low tables
(toms, congas) can be shared across pitches. Bright tables have to play at 1:1.

**RAM: array('h') against ulab.** The garbage collector does not scan the items of an `array` (`py/objarray.c:123`),
but it scans ulab ndarrays word by word. Building the kit as `array('h')` avoids that mark time. PR 72 builds ulab
tables today. `gc_ms + 3` must stay under 23 ms (`audiobudget.fits(gc_ms, 2048)`). Load WAVs with `readinto` after
seeking to the data chunk. Do not use `np.frombuffer(..., offset=44)` on a buffer you then drop: `frombuffer` keeps
no reference to its source, so the data can be freed under synthio.

**What it cannot do at all:** audio-rate FM, two filters on one note, note starts off the 23 ms grid, content above
about 11 kHz, and any pitch, amplitude or filter move faster than 11.6 ms.

## The three tiers

**Tier A: live synthio recipe.** Notes over shared tables (white noise, a DC table, the six-square METAL loop) or a
small table at 22,050 Hz, shaped by an amplitude LFO, a gate envelope, and an optional bend, filter or ring. Exponential
decays come from a 33-point LFO table read as T60. Each block step is about 100.8/tau dB (tau in ms), so tails with tau
of 80-100 ms or more are clean, and faster decays must live in a table. Everything stays editable, and RAM is 1-10 KB
per table. The cost is that every feature has to be mirrored in the preview (`virtualBox.ts`),
`firmware/sim/fake_synthio.py` and `firmware/tools/starter_levels.py`.

**Tier B: baked on the Mac, played by synthio.** Any algorithm, rendered at 48 kHz in drumlab, resampled to 22,050 Hz
and stored as `/sounds/kit/<name>.wav` plus a JSON sidecar. It plays as a ONE-SHOT or HEAD+LOOP Note, so it keeps
polyphony, the per-note filter, a shorter LENGTH, pitch as a ratio, choke and the effect send. It does not use
today's clip path, which is one dry, unpitched mixer voice (`hw.py:110-133`, `267-273`). Students cannot change the
core of the sound, only pitch, length (shorter only), tone, level and choke. Preview parity is the best of the three:
the app plays the same WAVs. RAM is 2 bytes per sample, and firmware flash is 0.

**Tier C: native C in the fork.** Two sizes:

- C0, small patches. `SYNTHIO_MAX_DUR` 256 to 64 gives 2.9 ms control steps for every recipe, students' own
  included. It is also a buffer size, so the mixer and every effect pull 4x as often and per-sample overhead rises.
  It needs a board bench first.
- C1, a `drumvoice` module: ported kicks, snares and metal, a modal bar for toms, congas, rim, clave and cowbell,
  a burst clap and a particle shaker. An estimated 30-210 cycles per sample per voice, under 250 B of state, and
  10-15 KB of flash. The frozen build has 19,924 B free, so flash must be freed first (dropping qrio, quirc and
  _bleio frees about 51 KB). The preview needs a WASM build of the same C.

drumlab models tier C as `C-ref`: a reference render of what the C voice would sound like, not something the box
can play today.

## Options per drum

RAM is for the tables the option adds. "Shared" means it only uses the shared METAL (8 KB) and NOISE_A (8 KB)
tables. All costs are estimates. The **bold** ids are the Dec 5 picks to audition first.

| Drum | ID | Tier | Method | RAM | Character |
|---|---|---|---|---|---|
| kick | K1 | A | Sweep head rendered at load, exact sine loop, exp tail | 2.9 KB | Round classic boom, PUNCH moves it to clicky |
| kick | **K2** | B | Pinged resonator with self-FM (Plaits port), head+loop | 5-7 KB (32 KB as one-shot) | The most analog kick here: real click, attack retune |
| kick | K3 | C | Native boom and punch kicks | under 250 B state | K2 with every macro live per hit |
| kick | K4 | C | `SYNTHIO_MAX_DUR` 64 under a table-free recipe | 0 | 16 pitch steps instead of 4, lifts every recipe |
| snare | S1 | A | Two-mode body table plus ring-noise wires | 8.9 KB + shared | A crack and a wire tail that never repeats |
| snare | **S2** | B | Five-mode shell plus rectified wire noise (Plaits port) | 8-10 KB per seed | The most convincing machine snare |
| snare | S3 | C | Native snare voice | about 220 B state | S2 with accent per hit |
| clap | **CP1** | A | Burst envelope table times ring noise, plus a band-passed tail | 2.7 KB + shared | Sample-exact 10 ms bursts, fresh noise each hit |
| clap | CP2 | B | Measured hand resonances, round-robin seeds | 11 KB per seed | The most natural clap: several hands |
| clap | CP3 | C | Native clap voice | about 40 B state | CP1 with fresh timing every hit |
| closed hat | HC1 | A | Six-square metal plus noise, baked tick | 3.2 KB + shared | Crisp metallic tick, faster than any block |
| closed hat | **HC2** | B | Six-square hat with SVF and VCA (Plaits port) | 4 KB per seed | The reference machine hat, darker under 11 kHz |
| closed hat | HC3 | C | Native metal voice, hat preset | about 80 B state | HC2, fully live |
| open hat | **HO1** | A | METAL loop plus ring-noise air, exp tail, real choke | shared | Metallic open hat that the closed hat cuts |
| open hat | HO2 | B | Long-decay hat (Plaits port) | 19.9 KB, 5.3 KB hybrid | Best open-hat timbre, heavy on RAM |
| open hat | HO3 | C | Native metal voice, two-stage choke | shared with HC3 | Natural pedal-like choke |
| cymbal | **CY1** | A | Two-band METAL plus noise wash (crash) | shared (ride ping 6.6 KB) | Smooth two-band crash, less spread than real |
| cymbal | CY2 | B | Baked crash head into CY1's live tail | 13.3 KB | Realistic strike spread, seam tuned by ear |
| cymbal | CY3 | C | Native metal voice, cymbal preset | shared with HC3 | CY2 in one voice |
| toms | T1 | A | Flick head, exact sine loop, exp tail | about 3.5 KB each | Punchy tuned toms, pure tone after 70 ms |
| toms | **T2** | B | Modal membrane (Bessel ratios) with tension glide | 5.6 KB shared, 17 KB for three | The most drum-like toms: glide and inharmonic attack |
| toms | T3 | C | Native modal voice, tom preset | about 100 B state | T2 with a glide that follows each hit |
| congas | **CG1** | A | Baked hits played as one-shots, one shared table | 8.9 KB shared, 26.6 KB for three | Smooth decays with a real slap |
| congas | CG2 | B | Modal hand drum, open and slap strokes | 17.8 KB | Realistic, with a choice of stroke |
| congas | CG3 | C | Native modal voice, conga preset | shared with T3 | Open-to-slap per hit |
| rim | R1 | A | Baked two-resonance crack | 1.6 KB | Sharp woody crack instead of a three-block blip |
| rim | **R2** | B | Pinged resonators with a fast VCA | 1.8 KB per seed | Close to the classic pinged rimshot |
| rim | R3 | C | Native modal voice, rim preset | shared with T3 | R2 with live tuning |
| clave | CL1 | A | Baked two-mode wooden tock | 2.7 KB | Ringing exp tock, not six linear steps |
| clave | **CL2** | B | Modal bar, wood presets (STK) | 3.6 KB per preset | Wooden, slightly inharmonic, the most natural |
| clave | CL3 | C | Native modal voice, clave preset | shared with T3 | CL2 with live pitch and hardness |
| cowbell | CB1 | A | Exact two-tone loop with a baked first slope | 5.3 KB | Clank, then ring, no aliasing |
| cowbell | **CB2** | B | PolyBLEP pulses at 540/800 Hz, both band centres | 5.3 KB head+loop, 15.5 KB one-shot | The classic two-tone bell, two-slope decay |
| cowbell | CB3 | C | Native metal voice, cowbell preset | shared with HC3 | CB2 with live tuning |
| shaker | **SH1** | A | Envelope table times ring noise, through a band | 3.5 KB + shared | Soft swelling chk, different every hit |
| shaker | SH2 | B | Particle model maraca and cabasa (STK Shakers) | 5.3 KB per seed | Real grain from discrete collisions |
| shaker | SH3 | C | Native particle voice | under 1 KB flash | SH2 with no tables |

The voicing target for the default kit is the classic analog drum-machine sound PR 72 aimed at. The cymbal pad is a
crash. The cowbell's band centre (about 860 Hz against 2.64 kHz; the sources disagree) is settled in the A/B
listening, which is why CB2 is rendered with both.

## Verifier corrections

Verifiers checked 49 claims against the fork's source. These corrections change the designs above. drumlab already
follows them.

**Envelopes.**

- A sustain-1 gate never frees its voice. Nothing releases a hit except a re-hit or a choke, so a 16-pad kit would
  pin channels. Use `Envelope(attack_time=0, decay_time=D, sustain_level=0, release_time=0.02)`, with D about
  2-3x a one-shot's length, or T60 under an LFO tail with the LFO table divided by `(1 - t/T60)`. The voice then frees
  itself, and re-hits and chokes cut in about 23 ms (`common.gate()`).
- A released note can lose its channel before its level reaches 0, whenever a press finds no free channel.

**Onsets.**

- synthio applies a new loudness only at a zero crossing in the block, or at the block end. Until then a fresh note
  plays at the channel's stale level: 0 on an unused channel, or the stolen note's gain. A sine head read from
  index 1 loses its first lobe, which is the click. Today's kick loses about 4.5 ms this way. Start every table with
  3 or more exact zeros (drumlab uses 4).
- A fresh once-LFO is one tick in at its first read. A negative `phase_offset` to undo that is harmless on the box
  but aborts on the unix coverage build (`LFO.c:40-41`). Construct LFOs with `phase_offset=0` and put any hold into
  the table.

**Noise.**

- A ring step larger than half the main table's `loop_end` skips the ring and plays the dry carrier
  (`__init__.c:250`). Wire, wash and air voices need a main waveform of 4 or more samples.
- After boot, two fresh channels both start with the ring phase at 0. Give paired noise voices different ring steps
  (for example 1.618 and 1.414), or they play identical noise.
- A baked noise tick is the same waveform on every hit and sounds like a machine gun on 16ths. The verifier
  suggested small playback-rate changes. The plan instead varies level and filter only, and never repitches bright
  tables.

**Shapes and loops.**

- Kick and tom sweeps should land on the loop pitch in finite time (about 3 tau, a 100-200 ms head, 4-9 KB), not as an
  open-ended exponential that needs 5-7 tau.
- A bend LFO bends the head too, in 11.6 ms steps. Keep it to a slow droop of a semitone or less.
- With a one-cycle sine loop, any inharmonic second mode must decay to about -50 dB inside the head.
- The cowbell's two tones share a period of 1,102.5 samples. The loop must be 2,205 samples (54 and 80 whole
  cycles), so 441 head samples plus a 2,205-sample loop works. A 2,646-sample loop would jump phase every 120 ms.
- The METAL loop is seamless only if every square has a whole number of cycles. At L = 4,410 the frequencies are
  quantised to 5 Hz steps.

**RAM.** Fully baked congas are the biggest item in a tier-A kit. The verifier puts an unshared tier-A kit at
85-180 KB, which fits the about 222 KB free on the frozen build but not the 119 KB of a non-frozen build, and it
pushes the heap toward the engine's 48 KB early-collection threshold (`engine.py:36`). Share one conga table, or use
a T1-style head+loop at 2-4 KB each.

**Other.**

- The mixer, every effect and each synth all tick LFOs, about 14 times per 23 ms fill. An LFO object shared with an
  effect advances at every reader's rate. Keep fresh objects per synth.
- The audiomixer fast path is gated on `__ARM_ARCH_7EM__`, which the M33 does not define, so the M33 takes the slow
  path with a float divide per sample (`Mixer.c:75-168`).
- The repitch error formula is for recorded content. For a single-cycle wavetable the error is set by table length:
  about -49 dB for the 512-sample sine at any pitch.

## Licences and clean-room rules

- **Plaits and stmlib** (Emilie Gillet, MIT). The drum, oscillator and resource code and `stmlib/dsp/*` may be ported.
  Keep this notice in every ported file and ship it in `sounds/kit/CREDITS.txt`: "MIT port of Plaits (c) Emilie
  Gillet". Some files in those repos are GPL-3.0 (the desktop test harnesses, `braids/resources/waveshapers.py`,
  `stmlib/ui/event_queue.h`, `stmlib/programming/serial`). Do not port them. The README asks derivatives not to use
  the maker's or the modules' names as product names. Our sound names are generic, so this holds.
- **STK ModalBar and Shakers** (Perry Cook and Gary Scavone, MIT-style). Keep the STK LICENSE text with any port.
  Option line: "STK (c) Perry Cook and Gary Scavone, notice in CREDITS". Its request to send changes upstream is not
  binding. The STK classes it flags for possible patents are the FM and waveguide ones, not ModalBar, Modal or
  Shakers.
- **ClaPD** is GPL. We use only the resonator numbers published in the Jylha and Erkut clap paper (CP2). No code.
- **style-drumsynth** and its weights have no licence, so all rights are reserved, and the model was trained on
  commercial samples. Not used.
- **Wave Alchemy samples.** Not used. Every sound on the box is synthesised.
- **Kellett's pink filter.** Its public-domain status is not established. If a pink source is needed, fit our own
  pinking filter from scratch.
- **Papers.** The 2014 ICMC/SMC cymbal circuit paper is CC BY 3.0: attribute it in the credits file, and redraw its
  Fig. 1 rather than reuse it. The DAFx-14 bass drum and AES cowbell papers are copyrighted: implement their
  equations and component values, but reproduce no text or figures.
- A university FPGA drum lab's pages and code state no licence. Only published equations from it are used.

Every drumlab `Option` carries one licence line: the Plaits line, the STK line, or "original". Student-facing text
and sound names never mention a company, a machine model or a module name.

## Dec 5 plan against the research track

**Dec 5 (release cut by Nov 29, dry run Nov 30 to Dec 3, freeze Dec 3).**

1. Core fixes in `sound.py` for every recipe: the sustain-0 envelope with a 20 ms release, `decay_ms` read as T60
   with an exponential amplitude LFO, an exponential pitch drop, ring noise on every noise voice, the 9,700 Hz
   filter cap, and the noise band kept when TONE moves. Mirror them in `virtualBox.ts`, `fake_synthio.py` and
   `starter_levels.py`, then re-pin LevelTest.
2. A `table` wave that loads `/sounds/kit/*.wav` into cached `array('h')` at project load and plays ONE-SHOT or
   HEAD+LOOP Notes.
3. The kit, baked with drumlab and picked by ear: the bold ids above, plus each drum's tier-A alternative. About
   65-75 KB of tables against 160-206 KB of free heap.
4. On box 1, with the busy pattern running: `mem_free`, `gc_ms` (must pass `audiobudget.fits(gc_ms, 2048)`),
   `dma_refill_recoveries` and `audio_cost_pct`. If RAM runs short, move the open hat, cymbal, clap and shaker to
   tier-A recipes over the shared METAL and noise tables.

Fallback if steps 2-3 slip past Nov 29: ship step 1 only and re-voice `project.json` with today's fields.

**Research track (after Dec 5).**

1. C0: bench `SYNTHIO_MAX_DUR` 64 with `bench_audio.py`.
2. A `model` field with three macros (PITCH, LENGTH and one character macro such as PUNCH, SNAP or METAL),
   expanded by one pure module shared by the box, the preview and the level tool. On-box head rendering with ulab,
   in 1,024-sample chunks.
3. C1: the `drumvoice` module with a WASM twin for the preview. Freeing flash for it means dropping modules, which
   needs a decision first.
4. An optional acoustic second kit: modal toms, a physical clap and a particle shaker.

Findings from both tracks go into `docs/workshop-audio-loop-notes.md` as they land.
