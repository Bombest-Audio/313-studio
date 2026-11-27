# Synth recipes for every kind of music: design draft (2026-11-26)

Draft from the research workflow. Not agreed yet. The critique follows the design.

# Design: high-quality synthesis for every kind of music on the 313 Box, driven by students' AI agents

Paths are relative to the worktree `/Users/thomasphillips/bombest-audio/313-studio/.claude/worktrees/unruffled-chatelet-1bf9b5`. I checked these research claims against the code: `sound.py:114-119` builds a gate with sustain 0, `sound.py:47-53` holds naive 512-sample tables, `sound.py:258` gives the layer an absolute pitch, and `engine.py:269` cuts a re-hit. I have not run anything. Every hardware cost below is an estimate until the bench in section 7 runs.

## 0. Principles

1. **Backward compatible.** Every new field defaults to "off". With the defaults, `notes_for()` builds today's notes, with one exception: saw and square get band-limited tables in place. That is open question Q1.
2. **The AI writes words, the app writes numbers.** Agents pick a preset name and set small whole-number moves. The resolver does the Hz and ms math once, in both TypeScript and Python, from one JSON file. `project.json` keeps fully resolved raw fields, so the playback path stays simple.
3. **The app and the firmware freeze at different times.**
   - Boxes are flashed at the Dec 3 freeze, so the firmware fields and `presets.json` freeze then.
   - Prompt text, the parser's tolerance and the examples live in the app, which deploys from `bom.best/313-studio`. They can keep improving until Dec 5, as long as they only emit fields the frozen firmware understands.
4. **Fail playable.** A clamp says what it changed. If a feature is missing (heap, old CircuitPython 9 filter API), the sound falls back to the nearest static sound and logs once. A held note releases itself after 10 s at most, so a lost pad-up can't leave a drone.

## 1. Recipe schema v2

### 1.1 New and changed fields on a sound

Today's fields are unchanged: `wave`, `pitch`, `attack_ms`, `decay_ms`, `tone_hz`, `resonance`, `volume`, `fx`, `layer`, `choke`, `clip`, `kit`.

| Field | Type, range, default | Meaning | Engine |
|---|---|---|---|
| `like` | preset name or null | How the sound was made. Read by the resolver; the engine ignores it. | none |
| `moves` | `{move: -3..3}` or null | Absolute move positions from the preset base. Engine ignores. | none |
| `drop.octaves` | **-6..6** (was 0..6) | Negative means start below and rise: scoops, risers, a coin jump | `drop_points` sign; bend clamp is ±12 |
| `sustain` | 0..1, default 0 | 0 is today's one-shot. Above 0 the note holds while the pad is down or the step gate is open. | ADSR envelope, constant amplitude |
| `release_ms` | 5..5000, default 200 | Fade after letting go. Used only when sustain > 0; a one-shot keeps the 20 ms gate. | `Envelope.release_time` |
| `hold_steps` | 0.25..16, default 1 | How long a beat step holds a sustain sound | engine step gate |
| `filter` | `"low"`, `"high"` or `"band"`, default `"low"` | Mode of the `tone_hz` filter | `make_filter(mode)` |
| `sweep` | `{octaves -4..4, ms 20..4000}` or null | Filter envelope. The cutoff starts at tone·2^oct and glides exponentially to `tone_hz`. Needs `tone_hz` > 0. | once-LFO on `Biquad.frequency` |
| `wobble` | `{rate "1/4"\|"1/8"\|"1/16"\|"1/8t" or Hz 0.05..12, octaves 0..4}` or null | Looping filter movement, synced to tempo when given as a fraction | looping LFO on `Biquad.frequency` |
| `voices` | 1..3, default 1 | Unison copies | N Notes |
| `detune_cents` | 0..40, default 0 | Spread of the unison copies (±) | `frequency·2^(c/1200)` |
| `glide_ms` | 0..1000, default 0 | Slide from this sound's last note. Above 0 the sound is mono. | once-LFO on bend |
| `vibrato` | `{rate_hz 0.5..10, cents 0..1200, delay_ms 0..2000}` or null | Pitch wobble. Cents up to 1200 also covers a siren. | LFO on bend, through Math |
| `ring_ratio` | 0 or 0.25..16, default 0 | Metallic or bell tone: the note times a sine at ratio × pitch | `ring_waveform` sine, `ring_frequency` |
| `chord` | `"5"`, `"maj"`, `"min"`, `"maj7"`, `"min7"`, `"sus4"`, `"min9"` or null | One hit plays the whole chord. Forces voices to 1. | N Notes |
| `layer.semis` | -24..36 (float) | Layer pitch relative to the main note. Fixes the layer-transpose bug. Wins over `layer.pitch`. | `sound.py:258` |

Ranges go into `SOUND_RANGES` (`project.py:20-24`). The new keys go into `SOUND_DEFAULTS` (`project.py:13-17`), so `validate.py:161-166` lets them through the live link.

Waves added: `warm` (tanh-shaped sine), `dirty` (hard-folded sine, odd harmonics), `pulse25`, `pulse12`, `organ` (a fixed gospel drawbar mix), and `chip_tri` (16-step triangle). The pulse and chip tables are deliberately not band-limited, because the aliasing is the chip sound.

Unknown keys are still kept by `project.py:115` (`s.update(given)`). The app now lists them back to the team instead of dropping them without a word.

### 1.2 Families

The family comes from the preset. It decides which moves apply and the note range that `octave` clamps to.

| Family | Typical fields | Note range | Plays as |
|---|---|---|---|
| drum (kit) | kit, pitch ratio, decay_ms, tone_hz, volume, choke | n/a | baked tables (unchanged) |
| drum (synth) | wave, pitch, drop, decay_ms, tone_hz, noise band | n/a | live |
| bass | wave, note, drop, sustain/release, sweep, wobble, voices, glide, layer.semis +12 | E1-E3 | live |
| lead | wave, note, sustain, vibrato, glide, voices | C3-C7 | live |
| pad | sustain, long attack and release, voices/detune, wobble (slow), fx | C2-C6 | live |
| keys | one-shot or sustain, layer.semis partials, ring_ratio, organ table | C2-C6 | live (EP and piano baked: after Dec 5) |
| pluck | one-shot, sweep, layer.semis | C2-C6 | live |
| bell | sine, ring_ratio, long decay, layer fundamental | C4-C7 | live |
| stab | chord, sweep, short decay, fx | C3-C5 | live (4 channels per hit) |
| fx | drop ±, sweep, vibrato, noise | n/a | live |
| noise | noise, band, wobble | n/a | live |

### 1.3 Live voices vs baked tables, and the RAM budget

**Live synthio voices:** everything except kit drums and the wave tables.

**Wave tables are baked on the Mac by drumlab** (`firmware/tools/drumlab/bake.py`, new `waves` target) into `/sounds/waves/`. They load only when the project uses them, the way kit tables do.

**Band-limited saw and square:**
- One 512-sample `'h'` table per octave band. The band tops are 55, 110, 220, 440, 880, 1760, 3520 and 7040 Hz.
- Each table has harmonics k ≤ N = floor(10,000 / f_top): 181, 90, 45, 22, 11, 5, 2 and 1. A square keeps only the odd ones.
- Apply Lanczos sigma, then peak-normalize to 32,000.
- At note-on, pick the smallest band whose top is at least pitch × 2^(maximum upward bend known at press). Glide-from and vibrato depth are known then.
- Above 7,040 Hz, play a sine.
- Cost: 8 tables × 1 KB = **8 KB per shape**.

| Item | Heap |
|---|---|
| Free after boot, echo on (given) | ~160 KB |
| Kit tables (drum project) | 65-75 KB |
| Band-limited saw / square / pulse25 (pulse25 only if a project asks for it as band-limited; chip pulse is a 0.5 KB naive table) | 8 / 8 / 8 KB |
| warm, dirty, organ, chip_tri, pulse12 | 0.5-1 KB each, ~4 KB together |
| Sine at 2,048 samples instead of 512 (-12 dB read noise) | +3 KB (Tier 2) |
| LFO table cache: 32 entries of about 66 B, plus sweep and wobble shapes | ~4 KB |
| Flanger used as chorus (30 ms) | ~1.3 KB plus buffers (after Dec 5) |
| Reverb | ~25 KB (after Dec 5; does not fit with a kit and echo) |
| **Floor: free heap after load** | **≥ 40 KB, or the 13-27 ms GC breaks `audiobudget.fits`** |

The worst case (kit plus saw plus square plus extras) is about 160 - 75 - 20 = 65 KB left, which passes. **Load rule:** if `gc.mem_free()` drops under 40 KB, skip loading further band-limited shapes. That sound falls back to the naive table, and the box logs "saw plays rough: not enough memory".

### 1.4 Six macros (moves) and their exact math

`m` is an integer from -3 to 3. It is an **absolute** position from the preset base `P`, never a step, so the resolved value is always f(P, m). The resolver order is fixed:
1. preset base
2. moves
3. `set` (raw expert fields)
4. range clamps
5. level guard

Pasting the same answer twice is a no-op, and m = 0 returns P exactly. Both properties are tested in Python and TypeScript.

| Move | Student words | Math |
|---|---|---|
| `bright` | bright, crisp, sharp, tinny, airy / dark, muffled, dull, underwater, warm | `tone = clamp(T0·1.6^m, max(2.5·pitch, 150), 9700)`. T0 is P.tone_hz, or 9700 if off. If m > 0 and P.tone_hz = 0, the tone stays off and only resonance moves. `resonance = clamp(P.res + 0.4·max(m,0), 0.5, 6)`. If a sweep is present, `sweep.octaves += 0.5·m` (clamped). |
| `punch` | punchy, hits harder, knock, slaps, snappy / soft, gentle, swell, fade in | `attack = clamp(max(P.attack,1)·3^(-m), 1, 2000)`; `drop.octaves = clamp(P.drop + 0.4·m, 0, 6)` (drum and bass only, and only when P.drop ≥ 0); `decay = P.decay·0.85^m`; `volume = P.vol·1.07^m`. On a kit drum: volume, decay and kit pitch ×1.03^m only. |
| `length` | long, ring out, boomy, tail / short, tight, choppy | `decay = clamp(P.decay·1.6^m, 5, 5000)`; `release = clamp(P.release·1.6^m, 5, 5000)`; `sweep.ms = P.sweep.ms·1.3^m` |
| `fat` | fat, thick, wide, huge, full / thin, small | m > 0: `voices = min(3, P.voices + min(m,2))`, `detune = clamp(P.det + 6·m, 0, 40)`. m < 0: `detune = P.det·0.5^|m|`, `layer.volume ·= 0.6^|m|`, and at m = -3, `voices = 1`. Refused on kit and chord sounds. |
| `grit` | dirty, gritty, crunchy, distorted, robot / clean, smooth, round | Wave ladders, one rung at \|m\| ≥ 2 and a second at 3: sine ↔ warm ↔ dirty and triangle ↔ saw ↔ (saw with resonance +1). `tone ·= 1.2^m`. At m ≥ 3 on bell or keys, also `ring_ratio` goes from 0 to 2.76. |
| `motion` | wobble, wub, wavy, vibrato, shaky / still, steady | bass, pad and noise: `wobble.octaves = clamp(P.wob + 0.6·m, 0, 4)`, with rate = P.rate or "1/8". lead and keys: `vibrato.cents = clamp(P.vib + 10·m, 0, 1200)`, rate 5.5 Hz, delay 250 ms. m < 0 scales P's motion by 0.5^\|m\|. |

Three direct moves share the same `moves` object, so the agent sees one list:
- `space`: `fx = clamp(P.fx + 0.2·m, 0, 1)`.
- `octave`: `note = P.note + 12·m` semitones, clamped to the family range.
- `louder`: `volume ·= 1.25^m`.

**Level guard (last step):**
- `peak(Q)` is Q / sqrt(1 - 1/(4Q²)) for Q > 0.707, else 1.
- `n` is voices × chord notes.
- `volume = min(volume, 0.85 / (peak(Q)·sqrt(n)))`, and then each voice plays at volume / n.
- This keeps the sum under the ±28,000 knee (`__init__.c:165-172`).
- When the guard lowers the volume, the before/after screen says "turned down so it won't clip".

## 2. Preset library (38)

`firmware/CIRCUITPY/lib/box/presets.json` is the single source. The app imports it the way `soundRecipe.ts:49` imports `kit.json`, and `lib/box/presets.py` reads it too.

**Recipe notation:** `w`=wave, `n`=note, `A/D/S/R`=attack ms/decay ms/sustain/release ms (S0 means a one-shot and D is a T60), `t`=tone_hz/Q/mode, `sw`=sweep oct/ms, `v`=voices×detune, `gl`=glide, `vib`=rate/cents/delay, `wob`=rate/oct, `dr`=drop oct/ms, `ring`, `L`=layer wave/semis/vol/decay, `fx`, `vol`.

**Needs:** H hold, BL band-limited table, T new table, FE sweep, GL glide, U unison, V vibrato, W wobble, R ring, C chord, N negative drop, LS layer.semis.

**Tier** is from section 6: 1 means built by Dec 3, 2 means Dec 3 if green, 3 means after Dec 5.

| Name | Fam | Genres | One line | Recipe | Needs | Tier |
|---|---|---|---|---|---|---|
| sub_bass | bass | trap, R&B, house | clean deep sub that holds | w sine, n A1, A2/D300/S0.9/R120, L sine/+12/0.25 | H LS | 1 |
| boom_bass | bass | trap, drill, boom bap, jersey club | long sine boom with a thump | w warm, n F1, A1/D1800/S0, dr 1.5/40, gl 90, L sine/+12/0.2/1200 | T GL LS | 1 |
| dirty_boom | bass | drill, rage, trap | distorted boom that cuts on small speakers | w dirty, n F1, A1/D1500/S0, dr 2/50, t 3000/0.7, gl 120 | T GL | 1 |
| growl_bass | bass | dnb, jungle, techno | thick detuned saws, slow moving filter | w saw, n A1, A5/D200/S1/R150, t 900/1.2, v 3×18, wob 0.3Hz/0.7 | H U W BL | 2 |
| acid_bass | bass | acid house, Detroit techno, electro | squelchy rubbery line, filter snaps shut | w saw, n C2, A1/D200/S0.6/R40, t 400/5, sw 3/220, gl 60, vol 0.55 | H FE GL BL | 2 |
| pluck_bass | bass | house, funk, afrobeats | short plucked synth bass with a sub | w saw, n E2, A2/D350/S0, t 700/1, sw 2/150, L sine/-12/0.5/350 | FE BL LS | 2 |
| funk_bass | bass | boom bap, synthwave, electro | round square bass with a little bite | w square, n E2, A2/D250/S0.5/R80, t 1200/1.5, sw 1.5/120 | H FE BL | 2 |
| organ_bass | bass | deep house, garage | warm organ bass | w organ, n C2, A2/D600/S0 | T | 1 |
| log_drum | bass | amapiano, afro house | knocky pitched log with slides | w warm, n C2, A1/D500/S0, dr 1/15, gl 80, L sine/+19/0.2/40 | T GL LS | 1 |
| wobble_bass | bass | dubstep, riddim, trap | filter wobbles with the beat | w saw, n A1, A2/D200/S1/R80, t 300/3, v 2×10, wob "1/8"/2.5 | H U W BL | 2 |
| chip_bass | bass | chiptune, game | stepped retro triangle bass | w chip_tri, n C2, A1/D150/S0.8/R10 | T H | 1 |
| square_lead | lead | synthwave, pop, game | hollow square lead with late vibrato | w square, n A4, A5/D200/S0.8/R150, t 4000/0.7, vib 5.5/15/250 | H V BL | 2 |
| saw_lead | lead | trance, EDM, pop | bright doubled saw lead that slides | w saw, n A4, A5/D200/S0.85/R200, t 3500/1, v 2×8, gl 70, vib 5.5/12/300, fx 0.25 | H U V GL BL | 2 |
| whistle | lead | west coast, R&B, trap | high gliding sine whistle | w sine, n C5, A30/D100/S1/R150, gl 120, vib 5.5/30/200, fx 0.3 | H V GL | 2 |
| chip_lead | lead | chiptune, game, trap | 8-bit pulse lead | w pulse25, n C5, A1/D50/S1/R10, vib 6/10/300 | T H V | 2 |
| flute | lead | reggaeton, dancehall, ambient | breathy soft flute | w triangle, n C5, A60/D100/S0.9/R120, vib 5/12/300, L noise/+0/0.15/300 | H V LS | 2 |
| hoover | lead | rave, jungle, hardcore | huge detuned saws that dip in | w saw, n C3, A10/D200/S1/R200, v 3×25, dr 1/150, t 5000/0.7 | H U BL | 2 |
| brass | lead | synthwave, funk, gospel, Detroit | blatty synth horn with a scoop | w saw, n C3, A30/D200/S0.7/R150, v 2×7, t 600/1.2, sw 2/250, dr -0.08/40 | H U FE N BL | 2 |
| e_piano | keys | R&B, neo-soul, lo-fi, gospel | soft bell-ish electric piano | w sine, n C4, A1/D2200/S0, L sine/+45.7/0.12/60, fx 0.15 | LS | 1 (baked version Tier 3) |
| organ | keys | gospel, house, reggae, church | drawbar organ that holds | w organ, n C3, A2/D50/S1/R30, vib 6.7/8/0 | T H V | 2 (Tier 1 without vib) |
| bell | bell | trap, ambient, lo-fi | glassy bell with a long ring | w sine, n C5, A1/D2500/S0, ring 3.5, L sine/0/0.5/3500, fx 0.3 | R LS | 2 |
| music_box | bell | lo-fi, ambient, game | tiny music box | w triangle, n C6, A1/D1100/S0, L sine/+12/0.3/500 | LS | 1 |
| marimba | keys | reggaeton, dancehall, afro | woody mallet | w sine, n C4, A1/D600/S0, L sine/+24/0.25/150 | LS | 1 |
| steel_drum | keys | dancehall, game | bright steel pan with a dip | w sine, n C4, A1/D1000/S0, dr 0.03/60, L sine/+12/0.35/700 | LS | 1 |
| kalimba | pluck | afrobeats, R&B, lo-fi | thumb piano | w sine, n C4, A1/D900/S0, L sine/+30.7/0.2/120 | LS | 1 |
| pluck | pluck | house, future bass, trap, pop | synth pluck that closes fast | w saw, n C4, A1/D450/S0, t 600/1.5, sw 3/200, fx 0.3 | FE BL | 2 (Tier 1: static tone 1800) |
| warm_pad | pad | lo-fi, R&B, ambient | soft slow pad | w triangle, n C3, A1200/D300/S1/R2500, t 1200/0.7, v 2×6, wob 0.2Hz/0.5, fx 0.4 | H U W | 2 |
| string_pad | pad | R&B, synthwave, Detroit, pop | string-machine strings | w saw, n C3, A600/D300/S0.85/R1500, t 2800/0.7, v 3×9, vib 5/6/500 | H U V BL | 2 |
| space_pad | pad | ambient, lo-fi | wide floating pad | w sine, n C3, A2000/D300/S1/R4000, v 2×5, L triangle/+12/0.3/4000, fx 0.7 | H U LS | 2 |
| chord_stab | stab | Detroit, dub techno, house | minor-seventh chord hit, dubby | w saw, n C3, A1/D350/S0, chord min7, t 1800/1, sw 1.5/180, fx 0.35 | C FE BL | 2 |
| house_stab | stab | house, garage | organ chord stab | w organ, n C3, A2/D300/S0, chord min7 | C T | 2 |
| zap | fx | electro, game, dancehall | laser zap | w square, n C6, A1/D160/S0, dr 3.5/90 | none | 1 |
| coin | fx | game, chiptune | pickup jump-up | w pulse25, n B5, A1/D300/S0, dr -0.42/50 | N T | 1 |
| riser | fx | EDM, pop, trap | noise that rises before a drop | w noise, t 5000/1.5/band, sw -4/4000, A3500/D600/S0 | FE | 2 |
| sub_drop | fx | trap, pop, cinematic | big falling boom | w sine, n E1, A1/D2000/S0, dr 2.5/1200, L noise/+0/0.4/300 | LS | 1 |
| siren | fx | jungle, dancehall, reggaeton | wailing siren | w square, n C5, A10/D100/S1/R100, vib 3/500/0, t 3000/0.7 | H V | 2 |
| ufo | fx | game, electro | warbly saucer | w sine, n C5, A1/D3000/S0, vib 8/300/0, fx 0.5 | V | 2 |
| wind | noise | ambient, cinematic | breathy wind | w noise, t 800/2/band, A1500/D200/S1/R2000, wob 0.15Hz/1.5 | H W | 2 |

Kit drums stay the 16 names from `kit.json` and are also in the preset list. Tier-3 presets (baked tables): `guitar` (a string-pluck baked table per octave), `piano`, `choir_ah` (vowel frames), `pulse_pad` (PWM), and `vinyl` (crackle loop).

## 3. Engine work in `sound.py` and `engine.py`

| # | Feature | How | Channels | CPU | Risk |
|---|---|---|---|---|---|
| E1 | layer.semis | `layer_hz = pitch·2^(semis/12)` at `sound.py:258`; the layer inherits the main bend | 0 | 0 | low |
| E2 | negative drop | `drop_points` with signed octaves; `drop_lfo` drops the `<= 0` early return (`sound.py:134`) | 0 | 0 | low |
| E3 | band-limited and new tables | bake in drumlab, load like `use_kit`, pick the band at note-on | 0 | 0 | low (RAM rule in 1.3) |
| E4 | hold: sustain and release | sustain > 0 gives `Envelope(attack, decay, sustain, release)` and `amplitude=volume` (no T60 LFO). `playing_notes` is keyed by `(name, note)`. Pad-up in `_pad_event` (`engine.py:598-613`) releases that pad's notes, including the fxsend copy. A beat step releases at `step_ms·hold_steps` through the existing `_cuts` list (`engine.py:282-295`). A 10 s safety cut. | holds until release | 0 | **medium**: touches the core hit path, choke and fxsend. Needs tests on CPython with `fake_synthio`. |
| E5 | polyphony per sound | A re-hit cuts only the same `(name, note)`. At most 4 notes per sound (the oldest is released). Drums always play one note, so they behave as today. `glide_ms` > 0 makes the sound mono. | up to 4 × voices | 0 | medium |
| E6 | glide | Store the last Hz per sound. If the last note is still sounding, `bend = Math(SUM, glide_lfo, drop_lfo, vib)`, where glide_lfo is a once-LFO from log2(old/new) to 0 over glide_ms. Under 150 ms it steps audibly at 11.6 ms, so the presets use 60-120 ms. | 0 | ~0 | low |
| E7 | sweep (filter envelope) | `Biquad(mode, frequency=LFO(once, table=2^(oct·(1-t)) normalized, scale=tone_hz), Q)`. The table is cached by (oct, ms). | 0 | ~300 cycles per block per note, negligible | **medium**: day-1 boxsim check that a BlockInput nested inside a note's Biquad is ticked (`Biquad.c:104-115`, `__init__.c:383-388`). Zipper under 80 ms. Not available on CircuitPython 9 (falls back to static). |
| E8 | wobble | Same as E7 with a looping LFO. A fraction rate is set from `beat.step_ms` at press, so a tempo change applies to the next hit. | 0 | ~0 | low once E7 works |
| E9 | vibrato | `LFO(rate, scale=cents/1200)`, times a once ramp over delay_ms via `Math(PRODUCT)`, fed into the E6 SUM | 0 | ~0 | low |
| E10 | unison | N Notes at ±detune, phase offset by setting `waveform_loop_start` per voice is **not** done (it changes pitch). Accept phase-aligned attacks. The fxsend copy plays voice 1 only. | ×N (max 3) | ~25 cycles/sample per voice | low. Channel exhaustion drops notes silently, so log when `len(active)` > 20. |
| E11 | ring_ratio | `ring_waveform=WAVES["sine"]`, `ring_frequency=ratio·pitch`, `ring_bend` = the same bend input | 0 | +12 cycles/sample | low |
| E12 | filter mode | `make_filter(..., mode)` already exists (`sound.py:155`) | 0 | 0 | low |
| E13 | chord | Intervals table. N Notes, voices forced to 1. | ×N (max 4) | ×N | low |
| E14 | `on_step` hook | `hooks.py` table, `safe_call(step)` on each step advance | 0 | Python per step | low |
| E15 (Tier 3) | Note pool, Flanger chorus, reverb, tremolo, PWM via `waveform_loop_end`, wavetable frames, sequencer steps with notes | | | | |

**Channel budget on the main synth (24):**
- A busy beat takes 6-8 drum hits at once.
- A pad chord takes 3 notes × 2 voices = 6.
- A bass takes 1-3.
- That adds up to about 17. The send synth carries only voice 1 of sounds with `fx` > 0.

## 4. Agent API

### 4.1 Sound answer shape (Simple mode)

This replaces the free-form recipe answer:

```json
{"edit": "bass", "like": "acid_bass", "note": "A1", "moves": {"bright": 2, "motion": 1}}
{"new": "lead", "like": "whistle", "note": "C5", "moves": {"space": 2}, "pad": 5}
[{"new": "pad", "like": "warm_pad"}, {"edit": "kick", "moves": {"punch": 2}}]
```

- Exactly one of `edit` (a name that exists) or `new` (`[a-z_][a-z0-9_]{0,15}`, the name the AI gives, no longer `my_sound_N`).
- `like` is a closed list. On `edit`, leaving it out keeps the sound's current `like`.
- `note` is a note name (C0-B8, `#` or `b`). A number is taken as Hz only if it is 20 or more and has a decimal point or is above 127. A plain integer from 0 to 127 is refused: "write a note name like A1".
- `moves` are absolute integers from -3 to 3. `set` is optional, for raw fields with units.
- `pad` (1-16) is optional and places the sound on a pad.
- An array of up to 4 is allowed.

**Parser (`soundRecipe.ts`, `replyBlocks.ts`):**
- Accept code blocks tagged `json`, `jsonc`, `js`, `javascript` or none.
- Strip `//` and `/* */` comments and trailing commas before `JSON.parse`.
- Map aliases: `sawtooth` to saw, `white noise` to noise, `pulse` to pulse25. Each alias is reported.
- Read `resonance`, `fx` and `choke` (they are dropped today at `soundRecipe.ts:141-153`).
- `between()` now records every clamp and every type swap.
- The old raw-recipe shape still parses and is treated as `new` with `set`.

**Accept screen:** a before/after table per field against `shownAgainst`, with clamp notes and the list of ignored keys. Accept writes absolute fields plus `like` and `moves`.

### 4.2 my_box.py additions (`lib/box/api.py`, `docs/box-api.md`: 8 lines)

```python
box.sounds.make("bass", like="acid_bass", note="A1")   # create or replace, returns the sound
box.sounds["bass"].tweak(bright=2, motion=1)            # absolute -3..3, same math as the app
box.sounds["bass"].play("C2")                           # note name; .play() = its own note
box.sounds["bass"].play(steps=3)                        # semitones from its own note
box.sounds["keys"].play("A3"); box.sounds["keys"].play("C4")  # different notes overlap (chord)
box.sounds["pad"].stop()                                # release held notes (all) or .stop("C3")
box.sounds["bass"].note = "E1"                          # sets pitch; .pitch (Hz) stays
box.music.key = "A minor"                               # scale for keys mode and scale()
box.music.scale(octave=3)                               # -> ["A3","B3","C4",...] (8 names)
@box.on_step
def step(n): ...                                        # every beat step, n = 0..15
```

- `.play(60)` raises: "play takes a note name like "C4", or steps=3". This kills the MIDI-or-Hz ambiguity. Today `.play()` takes no arguments, so nothing breaks.
- `tweak` with an unknown move raises "a sound has no move called brightr. Try one of: bright, punch, ...", which `friendly.ts:81` already turns into "Did you mean ...?".
- `KNOWN.Sound` (`friendly.ts:15`) gains `tweak`, `note`, `stop`, `like` and `make`.
- `.resonance` becomes a readable and writable property (range 0.5-6, level guard applied). `.cutoff` is aliased to `.tone` with a note in the error text.
- `make` and `tweak` only edit recipe data. No table is built until the next hit.
- Knob target `sounds.<name>.moves.<move>` sweeps from -3 to 3 (Tier 2).

### 4.3 Prompt pack (`docs/sound-words.md`, new)

It is pasted for `sound` and `code` asks. `box-api.md` stays short. `packText.ts:162-167` is replaced with:
1. **Rules.**
   - Change an existing sound with `edit` unless a new one is asked for.
   - Never invent a preset or move name.
   - Moves are positions from -3 to 3: write the new total. Notes are names.
   - `decay_ms` is milliseconds (1000 = 1 s); Python's `.decay` is seconds.
   - Nothing holds unless the preset holds.
   - The box has one speaker: below about 80 Hz needs the +12 layer.
   - Write one plain sentence before the code block.
2. **Facts, one fenced line per sound,** all tokens: `bass: like acid_bass, note A1, moves bright 1 punch 0, on pad 3`. Plus `key A minor, tempo 128`.
3. **Preset list:** 38 lines of "name: one-line description (family)".
4. **Word table:**

| Student says | Write |
|---|---|
| brighter, crisp, sharp, airy / darker, muffled, underwater, warmer | bright ±1 |
| punchy, hits harder, slaps, knock / softer, fade in | punch ±1 |
| longer, ring out / shorter, tight, choppy | length ±1 |
| fat, thick, wide, huge / thin | fat ±1 |
| dirty, gritty, crunchy, robot / clean, smooth | grit ±1 |
| wobble, wub, wavy, vibrato / steady | motion ±1 |
| spacey, echo, wet, far away / dry, close | space ±1 |
| deeper, lower / higher | octave ±1 |
| louder / quieter | louder ±1 |
| squelchy, acid | like acid_bass, or bright +2 |
| 8-bit, video game | like chip_lead or chip_bass |
| "a little" ×0.5 (round toward 0, min 1), "very / way" ×2, "too X" means the opposite of X | |
| fire, sauce, hard (vague) | drums: punch +1; others: grit +1, space +1, and say the guess |

5. **Style table:** the tempo and preset rows from the agentapi notes, with every tempo inside 60-180.
6. **Six worked examples (few-shot):**
   - "make the 808 hit harder" goes to `{"edit":"boom","moves":{"punch":2}}`.
   - "darker and more spacey keys"
   - "the snare is too harsh" goes to bright -1.
   - "give the bass a wobble"
   - "a dreamy pad on pad 9"
   - "make it sound like a real guitar": the nearest preset is `pluck`, and the prose says the box can't do a real guitar.
7. **The reply shape** (4.1), with every allowed key.

`INTRO` (`packText.ts:129`) adds the melody game. `api.py:4` drops the brand name.

### 4.4 Validation and errors (same text on the firmware and in the app)

- An unknown `like` or move gives "There is no preset called X. Try Y" (`editDistance`, `friendly.ts:32`).
- `edit` of a missing sound gives "There is no sound called lead. Your sounds: kick, snare, bass".
- A value out of range is clamped and stated: "bright 5 is past the end: used 3".
- A move that doesn't fit the sound gives "the kick is a kit drum: it takes punch, bright, length, space, louder".
- A paste that changes nothing gives "That is already how bass sounds".
- A refusal offers a "Copy a fix-up prompt" button, which carries the rules plus the refusal text, fenced.

## 5. Melodic playing

- **Key:** `project.json` gets `"music": {"key": "A", "scale": "minor_pent"}`.
  - Scales: major, minor, dorian, phrygian, harmonic_minor, major_pent, minor_pent, blues, chromatic.
  - The team picks the key from a dropdown on the Sounds page or with `box.music.key`. The AI sees it in the facts.
  - The default is A minor pentatonic, so any pad combination sounds right (Q3).
- **Keys mode for pads:** `"keys": {"sound": "lead", "octave": 4, "layout": "scale"}`.
  - Pad n (0 is bottom-left, per `docs/box-ux.md`) plays scale degree n from the tonic at that octave. A 5-note scale covers 3 octaves plus one note.
  - `chromatic` plays n semitones.
  - Pad down plays and holds; pad up releases (E4). Overlapping pads give chords (E5).
  - Octave ±1 comes from two on-box keys in keys mode.
  - **`box-ux.md` must change first** (Q2). Until that is settled, keys mode is reachable from code only (`examples/keys.py`).
- **Chords:** live through the `chord` field (stabs), or through several `.play()` calls on one sound. Each sound allows at most 4 notes at once.
- **Basslines and arps on the beat (Dec 3):** `@box.on_step`, plus `.play(scale[i])`. A per-step note format in the beat (`"bass": "1 . 3 . 5 ..."`, scale degrees) comes after Dec 5. It touches `project.py:148-159`, the Beat page, the simulator and the preview.
- **Retire n1..n16:** `melodic_synth`, `rhythm_game`, `toolkit` and `midi_controller` switch to one keys sound plus `music.key`. The old projects still load.

## 6. Scope split (today Nov 26, freeze Dec 3)

**Tier 1: build, box-test and freeze by Dec 3.** About 4 days, scheduled alongside the drum kit.
- **Firmware:**
  - E1 layer.semis, E2 negative drop, E3 band-limited saw and square plus warm, dirty, organ, chip_tri, pulse25 and pulse12
  - E4 hold, E5 per-note polyphony, E6 glide, E12 filter mode, E14 on_step
  - `play(note)`, `stop`, `.note`, `music.key`, `scale()`, `make`, `tweak`
  - `presets.json` with `presets.py`
  - range and default entries in `project.py` and `validate.py`
  - mirrors in `fake_synthio.py`, `simbox.py`, `virtualBox.ts` and `starter_levels.py`
- **App:**
  - the TypeScript resolver, with golden vectors against Python
  - the parser fixes in 4.1
  - edit vs new and a pad target
  - the facts line, `sound-words.md` and the before/after screen

**Tier 2: Dec 3 only if Tier 1 is green on the box by Nov 30.**
- E7 sweep and E8 wobble together, after the day-1 boxsim check
- E9 vibrato, E10 unison, E11 ring, E13 chord
- the knob move target

A preset whose Tier 2 need is cut gets dropped from `presets.json` at the freeze, rather than shipping a broken approximation (Q6).

**After Dec 5 (the app can still improve prompts until Dec 5):**
- reverb, Flanger chorus, phaser
- tremolo, PWM and wavetable scan
- baked EP, piano, string-pluck and vowel tables
- the Note pool for GC
- beat steps with notes
- organ drawbars field, 2,048-sample sine

## 7. Verification plan

1. **Unit tests (CPython):**
   - `test_presets.py`: m = 0 returns P exactly; +a then -a returns the original; every preset × every move stays in range; the level guard holds.
   - Matching `presets.test.ts` with shared golden vectors.
   - Engine tests: hold and release on pad-up; re-hit of the same note cuts; different notes overlap; the 4-note cap; glide state; the 10 s safety cut; the fxsend copy is released together with the note.
   - `test_engine_parts.py` checks the module names (`presets` is fine; never name a module `music`).
2. **boxsim renders** (`firmware/tools/drumlab/boxsim`, the real synthio C). Every preset at low, mid and high notes, and every move at -3, 0 and +3. Automatic checks:
   - peak under -1 dBFS, including a 4-note chord with 3 voices
   - alias energy (non-harmonic bins above 2 kHz) of the band-limited saw at least 30 dB under the naive saw at A4
   - `bright` raises the spectral centroid monotonically, `punch` raises the 30 ms crest factor, `length` raises T60
   - sweep and wobble actually move the centroid over time; this is the day-1 E7 gate
3. **A/B listening.** Each preset from the box speaker against headphones, against a reference description sheet. Thomas, plus 2-3 students if possible. Check that the bass is audible on the box speaker.
4. **40-prompt agent eval.**
   - The 40 cases from the agentapi notes, on the E, K and M fixtures.
   - Answers collected by pasting each built prompt into the chat models the organizers will hand out (Q4), 2-3 runs each, stored in `app/test/fixtures/sound-answers/`.
   - A vitest test runs parse, then resolve, and asserts the target, the preset set and the move signs.
   - Target: at least 90% pass per model before Dec 3, and it is rerun on every prompt change up to Dec 5.
5. **On-box bench.** Extend `firmware/tools/bench_audio_box.py:84-99`:
   - `gc.mem_free()` after loading kit plus saw plus square: must be 40 KB or more.
   - 20 held notes with sweep, unison and the beat running.
   - Measured GC ms against `audiobudget.fits`.
   - 16th-note arpeggios at 180 BPM through `on_step` for 2 minutes with no xruns.
   - Effects on and off.
   - The hardware modules are still unproven on the P5 board until bring-up. Every result is stated with that caveat.

## Open questions for Thomas

- **Q1.** Replace `saw` and `square` with band-limited tables in place? This changes every existing project's sound, for the better: brighter projects get cleaner. The alternative is new names. I recommend in place.
- **Q2.** Keys mode on the box: which keys toggle it and shift the octave (a `box-ux.md` change)? Or code-only for the event?
- **Q3.** Default scale: A minor pentatonic (safe), or A minor?
- **Q4.** Which chat models will the organizers' accounts use? The eval needs the real ones.
- **Q5.** Reverb: spend about 25 KB after Dec 5, or never? It doesn't fit alongside the kit and the echoes.
- **Q6.** If Tier 2 slips: drop the presets that need it, or ship static approximations under the same names?
- **Q7.** Moves as absolute positions, not steps. This makes "even brighter" depend on the facts line being correct. Agreed?
- **Q8.** Speaker low-end at bring-up: if it rolls off above 80 Hz, every bass preset keeps the +12 layer by default.

# Critique

1. **Blocker: the RAM budget uses an old kit size.** The design counts kit tables at 65-75 KB. The kit that shipped in `0cb8f68` has 18 tables totalling 59,227 samples, which is about 118 KB (`firmware/CIRCUITPY/sounds/kit/kit.json`). The starter `project.json` uses all 16 drums, so all of it loads (`kit.py:243` `tables_for`). So "160 - 75 - 20 = 65 KB left" is really about 22 KB, under the 40 KB floor the design sets for itself. **Fix:** remeasure on the frozen build with the kit loaded before Tier 1 starts. Make band-limited saw/square opt-in per project rather than always loaded. Budget from the measured number.

2. **Blocker: the memory rule uses a reading that is wrong on the event firmware.** On the frozen build, `gc.mem_free()` reports `info.free + info.max_new_split`. It showed 145 KB free while the heap pieces were full, and each call costs about 4.4 ms (`docs/research-phase3a.md:183-189`, `:212`). The 40 KB link to `audiobudget.fits` is also wrong. Collection time depends on live heap, not free heap, and the engine already plans collections with `gcplan.py` from `gc.mem_alloc()` against a learned ceiling. **Fix:** at load time, decide from `gc.mem_alloc()` against the `gcplan` ceiling, or catch `MemoryError` while allocating the tables. Drop the `mem_free` floor.

3. **Blocker: `presets.json` will not be on the event box.** `stage_frozen.py:12` freezes only `*.py`. `release.sh:102` copies the drive with `--exclude ./lib/box`. So `lib/box/presets.json` exists in neither place, and `presets.py`, `make()` and `tweak()` fail on the event firmware. **Fix:** generate `lib/box/presets.py` from the JSON at build time, as tuples so it stays in flash, and check the two match in a test. Or put the JSON under `/sounds/`.

4. **Blocker: resonance clips inside the filter, and lowering volume can't stop it.** The order per note is: table times ring, then the Biquad, then loudness (`__init__.c:376-391`). The Biquad saturates its own output at 16 bits (`Biquad.c:200`). So a full-scale table (AMP 32000) through Q 5 (about +14 dB at the cutoff) clips at the cutoff whatever `volume` is. The level guard in 1.4 only lowers volume, so acid_bass (Q 5), wobble_bass (Q 3) and resonance from the `bright` move all clip. **Fix:** cut level *before* the filter. A 4-sample constant ring table at 32000/peak(Q), with any nonzero `ring_frequency`, scales the signal ahead of the Biquad for about 12 cycles per sample. Use it on every voice where peak(Q) > 1. Or bake the band tables at -6 and -12 dB copies.

5. **Blocker: the move math has no base for sounds without `like`, and that is every sound today.** Moves are "absolute from preset base P". On `edit`, a missing `like` "keeps the current like", which is null for every sound in the starter, K, E and M projects. Family, and so the allowed moves and note ranges, also comes from the preset. So eval prompts 1, 2, 3, 5, 7, 8, 17, 18, 20, 21, 23 and 35 have no P and no family. **Fix:** on the first edit of a sound with `like: null`, store its current raw recipe as `base` (and `like: "custom"`). Infer the family from the wave and the pitch (kit gives drum, noise gives noise, under 110 Hz gives bass, else lead). Write golden tests for custom-base sounds.

6. **Blocker: the Dec 3 scope doesn't fit.** Today is Nov 26 (Thanksgiving). `docs/build-plan.md` has the Week 2 and 3 gates still open and Nov 30-Dec 3 set aside for the dry run. `docs/research-drum-synthesis.md:273` cuts the release on Nov 29. "Describe a sound" is third in the cut order (`build-plan.md`). Tier 1 is about 4 days of work on top of the drum kit:
   - E1-E6, E12 and E14, with E4 rated medium risk in the core hit path
   - the API additions
   - a Python and TypeScript resolver with golden vectors
   - the parser rewrite and the before/after screen
   - mirrors in 4 places
   - a 40-prompt eval run by hand in real chats

   Tier 2 then lands on the dry-run days. **Fix:** cut Tier 1 to E1, E2, E3 (behind a project flag), E4 with exponential release, E12, `play(note)` and `stop`.
   - Do presets and moves in the app only. The firmware stores resolved raw fields anyway, so drop `make` and `tweak` from the firmware until after Dec 5.
   - Move E5, E6, E14 and all of Tier 2 after Dec 5. Gate on the bench by Nov 29, not Nov 30.

7. **Major: the virtual box needs a full second implementation, and the estimate leaves it out.** The page's audio is Web Audio in `app/src/audio/virtualBox.ts` (`planVoices`, `createBiquadFilter`, a `linearRampToValueAtTime` envelope), not synthio. Every new feature needs its own TypeScript version there: hold with note-off messages from `sim/web.py`, glide, sweep, wobble, vibrato, unison, ring, chord and the new tables as PeriodicWave. `firmware/sim/fake_synthio.py` has no `Math` class, so any `synthio.Math` in `sound.py` breaks the simulator and the tests until one is added. **Fix:** list this as its own work item, and accept "the preview plays a simplified version" for Tier 2 features.

8. **Major: retiring n1..n16 breaks the melody game, and makes the M prompts impossible.** `examples/rhythm_game.py` reads the tune from `box.beat.sounds_at(step)`, one sound per pitch, because the beat can't carry a pitch (notes per step are after Dec 5). `midi_controller` also relies on a fixed note per pad. Meanwhile edit arrays hold at most 4, so "make the synth sound like a video game" on M can't reach n1..n16. And `edit` plus a new `like` with no `note` would reset all 16 pitches to the preset's note. **Fix:** don't retire n1..n16 for Dec 5. Allow `"edit": "n*"` or a list of names, and say that `edit` with `like` keeps each sound's pitch unless `note` is given.

9. **Major: the stored `like`/`moves` go stale.** Knobs (`mapping.py` SOUND_PARAMS), Sounds page sliders, `.tone =` in code, live-link `set` and the expert `set` field all change raw fields without updating `moves`. The facts line then says "bright 2" for a tone the student has since moved. The next AI edit re-resolves from P and silently throws away the knob or slider change. **Fix:** when `resolve(P, moves)` no longer equals the raw fields, show `moves custom` in the facts line and resolve the next edit from the current raw fields. Or have any raw edit save a new `base` and zero the moves.

10. **Major: the answer shape can't express style asks.** The 4.1 shape has no tempo, effects or swing keys, but prompts 10 ("Detroit techno"), 33 ("make it lo-fi") and 34 ("boom bap") expect a tempo or effect change, and the style table tells the AI to set them. **Fix:** add an optional `{"project": {"tempo": 60-180, "swing": 0-0.6, "effects": {...}}}` element with the same clamp-and-say rules. Or the rules send style asks to the Code page (`box.beat.tempo`, `box.effects.set`) and say so.

11. **Major: the move names don't match the 40-prompt harness, and some moves do nothing in some places.**
    - The harness uses brighter, longer, softer, squelch, metal and retro. The design uses bright, length, punch-, grit and motion. The expected-edit column must be rewritten before anything is scored.
    - `octave` is not on the kit list ("kick takes punch, bright, length, space, louder"), so prompt 27 ("tune the kick lower") is refused. Add `octave` on kit as pitch ratio ×2^m within 0.5-2.
    - `grit` ±1 only changes tone ×1.2 (the wave rung starts at |m|≥2), so the word table's "dirty → grit +1" is close to inaudible, and square isn't on any wave ladder. Put the rungs at |m|≥1 and 2, and add square → pulse25 → pulse12.
    - `bright` +m with `tone_hz` 0 moves only resonance, with no filter for it to act on, so it does nothing. That is the default for synth sounds, and the boxsim "centroid rises" check would fail. On untoned sounds, step the wave ladder or turn on a layer at +12.
    - `motion` on a sound with `tone_hz` 0 sets a wobble that needs a tone, so nothing happens. Give it a default tone of 4×pitch.

12. **Major: the level guard attenuates twice and protects the wrong thing.** `volume = min(volume, 0.85/(peak·√n))`, then every voice plays volume/n. A 4-note chord ends up at 0.425/4 per voice, a coherent peak of 0.425 (about -7 dB). So "fat" and "chord" get quieter, and the ±28,000 knee is on the whole synth's mix (`__init__.h:17-19`), not per sound. **Fix:** use per-voice `volume/n` with no √n term. Handle the clip risk across sounds once, in the starter levels (`starter_levels.py`), not per sound.

13. **Major: held notes can starve drums of channels.** When none of the 24 channels is free, synthio steals only *released* notes and otherwise drops the new press silently (`__init__.c:474-495`). Notes still held (E4), with a 10 s safety cut, plus unison ×3 and chords ×4 per sound, can make kicks vanish. The design only logs when more than 20 are active. **Fix:** count channels in the engine and cap melodic notes (for example at 14). Before a drum press, release the oldest melodic note when the count is near 24.

14. **Major: held notes on a linear envelope sound worse.** Sustain > 0 drops the exponential T60 LFO, so decay and release are linear in amplitude. That hangs and then drops off, worst on 2-4 s pad releases. Also, the release rate is set from `sustain_level` (`__init__.c:91-96`), so a note released mid-attack or with a low sustain takes up to 1/sustain × `release_ms`. **Fix:** on note-off, set `note.amplitude` to a cached once-LFO with the exponential release divided by the gate (as `amp_points` already does). Document that the release time is measured from the sustain level.

15. **Major: notes played from code have no clear owner, so drones are likely.** "Pad-up releases that pad's notes" doesn't cover `.play("C3")` called from `on_pad` or `every`. AI code rarely writes `.stop()` in `on_release`, so sustain sounds would hold for 10 s, four at a time. A held LIVE pad also rolls (`roll.py`, HOLD_MS 200) while holding. **Fix:**
    - Code `.play(note)` gates for `hold_steps × step_ms` unless `hold=True`.
    - Notes played inside an `on_pad(n)` hook belong to pad n.
    - Sustain sounds don't roll.

16. **Major: the zap loses its character under the band-picking rule.** The rule picks the band by peak bent pitch (pitch × 2^bend). Zap is a square at C6 with a 3.5-octave drop, so it starts at about 11.8 kHz. That is above 7,040 Hz, so the whole note plays as a sine. Its first block or two are also above Nyquist and skipped (`__init__.c:227-230`). **Fix:** pick the band from the target pitch × 2^min(bend, 1 octave), and accept aliasing during fast sweeps. Or exempt fx and drum families.

17. **Major: filter cutoffs driven by an LFO are not clamped.** `Biquad.c:104` feeds `f0` straight into `fast_sincos`. A sweep (tone·2^oct, and `bright` adds 0.5·m octaves) or a wobble of up to 4 octaves easily goes past 9,700 Hz or below about 30 Hz (where the low cutoff can stick with DC). **Fix:** clamp in the table build for sweeps, and wrap wobble in `Math(MAX, Math(MIN, lfo, 9700), 30)` (MIN and MAX exist, `shared-bindings/synthio/Math.c`).

18. **Major: genre coverage has gaps.** Signature sounds with no preset, even planned:
    - vocal or vowel chop (pop, future bass, house, jersey club, afrobeats). A one-formant saw through a band-pass can be done with E12.
    - air horn (reggaeton, dancehall, trap). Chord "5" plus unison squares.
    - supersaw chord (future bass, trance)
    - chip noise for chiptune drums
    - lo-fi hiss and crackle

    Guitar, piano and choir are Tier 3, so highlife or afrobeats guitar and house piano get only stand-ins. **Fix:** add `vox_ah`, `air_horn`, `big_chord` (chord min7, voices 2) and `hiss` as presets that can be built from Tier 1-2 parts. Point "guitar" at kalimba or pluck in the word table.

19. **Major: per-press garbage arrives in Tier 1, but the note pool waits until after Dec 5.** Each voice builds about 6-9 objects (Note, Envelope, amp LFO, glide, vibrato, ramp, Math, Biquad, sweep). Twelve voices per chord hit, or 16th-note arps at 180 BPM through `on_step`, multiply the garbage the 23 ms block budget has to absorb. Glide tables keyed by old/new ratio would also thrash the 32-entry `_cached` table (`sound.py:70-76`). **Fix:** key glide tables by ms only, with a fixed shape and the octaves as `scale`. Ship arps only after the bench passes, or pull the Note pool into Tier 2.

20. **Minor: the Hz-or-note rule can't be implemented.** "Hz only if it has a decimal point" has no meaning after `JSON.parse`, because 60 and 60.0 are the same number. **Fix:** `note` must be a string. Hz goes only in `set.pitch`.

21. **Minor: brand names in student-facing text.**
    - "hoover" is a company's brand name, and the project's CLAUDE.md bans company names in D-Hack material. Rename it `rave_saw`.
    - "808" in worked example 1 is a hardware model. Keep it only as an input word in the word table, never in a preset name or the app's own words.
    - `lib/box/__init__.py:2` also says "Gemini", besides `api.py:4`.

22. **Minor: the error text won't match the hint regex.** `friendly.ts:81` matches only `has no setting called X. Try one of:`. "has no move called" won't produce a "Did you mean". **Fix:** reuse the "setting" wording or widen the regex.

23. **Minor: `play(steps=3)` collides with beat steps.** Students and AIs read "steps" as sequencer steps. **Fix:** `play(up=3)` or `semis=3`.

24. **Minor: the "Your sound" mission won't tick when the AI edits.** The default `edit` leaves `teamSoundOnPad` (`missions.ts:43-45`) false, because no new sound reaches a pad. **Fix:** prefer `new` with `pad` while mission 2 is open, or count an edited starter sound placed on a pad. The e2e tests expect `my_sound` (`app/e2e/missions.mjs:164`, `handover.mjs:154-183`) and need updating.

25. **Minor: backward compatibility.**
    - Q1 in place changes the loudness of every saw or square in the starter projects (`effects_box`, `pocket_synth`), so LevelTest and `starter_levels.py` must be re-pinned.
    - E1 makes layers inherit the main bend, which changes existing sounds that have a layer and a drop. Only inherit when `semis` is set.
    - The 10 s safety cut kills held ambient drones. Use 30 s, and release early only when `hw.pad_pressed(n)` is false.
    - `ring_ratio` is silently dropped above Nyquist (`__init__.c:216-219`). Clamp the ratio so ratio × pitch < 11 kHz.

**Prompt walk (11 cases, by the harness number in the research notes):**

| # | Prompt | Result |
|---|---|---|
| 1 | E bass "hit harder" | No P or family, fails (5). |
| 3 | "deeper" | Note clamps to E1, which is only -5 semitones from A1. Inaudible on the speaker. |
| 4 | "squelchy acid" | acid_bass is Tier 2, and at Q 5 it clips (4). |
| 6 | K trap boom | Works (new boom_bass, length +1). |
| 9 | M "video game" | 16 sounds against an array of 4. Pitches reset (8). |
| 10 | "Detroit techno" | No tempo or effects key (10). |
| 17 | "bell more metallic" | No family; the ring appears only at grit +3 (5, 11). |
| 22 | "lead brighter" | Refused, with the sound list. Works. |
| 26 | "hats crispier" | Array of 2 kit edits. Works. |
| 27 | "kick lower" | Refused: `octave` isn't on the kit list (11). |
| 37 | "even brighter" | Works only if the moves aren't stale (9). |

I read the source but didn't run anything: no tests, no boxsim, no box. The kit size, the frozen-release packaging and the filter clipping were checked in the code and kit files above. The CPU and garbage figures are estimates until the bench runs.
