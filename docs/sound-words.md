# Sound words

What students say about a sound, and what to write in a Sounds answer for it. This page is the single source:
`app/src/ai/soundWords.ts` reads the table below into the Sounds prompt, and `app/test/soundPrompts.test.ts` checks that
every preset and move named here exists (`docs/presets.json`).

How to read the Write column:

- `like NAME` starts the sound from the preset NAME.
- `MOVE +1` or `MOVE -1` moves the sound one step from how it is now. The moves are bright, punch, length, space and fat,
  each a whole number from -3 to 3. "A little" is 1, "more", "very" or "way" is 2 or 3. "Too X" means the opposite of X.
- `note lower` or `note higher` writes a new note: an octave (12 half steps) down or up, or a few half steps for "a bit".
- `volume up` or `volume down` sets `volume` (0 to 1) a step from where it is.
- `hold true` keeps the sound playing while the pad is down. `hold false` plays it once.
- `filter high` keeps only the top (thin, no bass). `filter band` keeps a narrow middle (nasal, phone, radio).
- `wave NAME` swaps the wave: sine, triangle, square, saw or pulse.
- `not on the box yet` means the box can't do it: say so in one plain sentence and pick the nearest change.

| Student says | Write | Say |
| --- | --- | --- |
| brighter, crisp, crispy, sharp, clear, airy, more treble | bright +1 | |
| darker, warmer, muffled, dull, underwater, too harsh, too sharp | bright -1 | |
| punchy, hits harder, slaps, snappy, knock, more attack | punch +1 | |
| softer, gentle, smooth, fade in, swell, less attack | punch -1 | |
| longer, rings out, sustain longer, more tail | length +1 | |
| shorter, tight, choppy, staccato, too long | length -1 | |
| fat, fatter, thick, huge, full, wide, more bass | fat +1 | |
| thin, small, lighter, less bass | fat -1 | |
| spacey, echo, wet, far away, roomy, dreamy | space +1 | |
| dry, close, no echo, upfront | space -1 | |
| lower, deeper, drop it down | note lower | |
| higher, up an octave | note higher | |
| louder, turn it up | volume up | |
| quieter, too loud, turn it down | volume down | |
| holds, keeps playing while I hold the pad, sustained | hold true | |
| one shot, stops by itself | hold false | |
| thin like a phone, radio, telephone, nasal | filter band | |
| no bass, only the top, tinny | filter high | |
| gritty, dirty, crunchy, buzzy, harsh on purpose | wave saw, bright +1 | The box has no distortion per sound: drive, in Controls then Effects, does the rest. |
| robot, metallic, glassy | like bell, filter band | |
| plucky, picked | like pluck | |
| wobbly, wub, wobble, vibrato, slide, glide, warble | not on the box yet | The box can't wobble or slide a sound yet. |
| squelchy, acid, rubbery | like acid_bass | |
| growl, reese, dark rolling bass | like reese_bass | |
| sub, deep bass that holds | like sub_bass | |
| booming bass, big trap bass, long bass hit | like boom_bass | |
| bass guitar, funky bass | like pluck_bass | The box has no real guitar: this is a synth stand-in. |
| video game, 8-bit, retro game, old console, chiptune | like chip_lead | |
| 80s, synthwave, retro lead | like square_lead | |
| big lead, trance, rave lead, edm lead | like saw_lead | |
| piano, keys, electric piano, soft keys | like ep_keys | The box has no real piano: this is a soft electric piano stand-in. |
| organ, church, gospel organ | like organ | |
| marimba, mallet, woody | like marimba | |
| bell, chime, music box, glass | like bell | |
| guitar, harp, kalimba | like pluck | The box has no real guitar: a pluck is the closest. |
| strings, orchestra, movie, cinematic | like string_pad | |
| pad, dreamy background, ambient, calm | like soft_pad | |
| stab, house hit, rave hit | like stab | |
| chord, techno chord, dub chord | like chord_stab | |
| laser, pew, space gun | like laser | |
| zap, zip, blip | like zap | |
| riser, build up, before the drop, whoosh up | like riser | |
| siren, alarm | not on the box yet | The box can't do a siren yet: a riser is the closest. |
| boom bap | like boom_bass, punch +1 | On drums: punch +1 on kick and snare. Tempo lives on the Beat page. |
| trap | like boom_bass | Bell and pluck melodies fit trap too. |
| drill | like boom_bass, note lower | |
| Detroit techno, techno | like chord_stab | acid_bass and string_pad fit too. Tempo lives on the Beat page. |
| house | like stab | organ and pluck_bass fit house too. |
| lo-fi, chill, study beats | like ep_keys, bright -1, space +1 | The lo-fi effect is in Controls, then Effects. |
| R&B, neo soul, smooth | like ep_keys | sub_bass and soft_pad fit too. |
| drum and bass, jungle | like reese_bass | |
| reggaeton, dancehall, afrobeats | like marimba | |
| fire, hard, sauce, hype, better | punch +1, space +1 | Vague: name the change you picked in one sentence. |
