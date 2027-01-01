# Live link: app <-> box protocol

One USB serial port (USB CDC, CircuitPython's console) carries three things:

1. **Console text**: whatever the box prints (engine logs, team `print()`s, tracebacks, the REPL prompt).
2. **Live-link messages**: single lines `@313 <json>` in both directions. Everything else is console text.
3. **Raw REPL sessions** for saving files (see Saving). Live-link parsing pauses during them.

Code: `firmware/CIRCUITPY/lib/box/link.py` (box) and `app/src/serial/link.ts` (app). Tests on both sides.

## Box -> app

| Message | When |
| --- | --- |
| `{"hello": {"engine", "format", "project", "sounds", "hooks", "usb_power", "addons", "sensors", "serial"}}` | Engine start, and on `{"cmd":"hello"}`. See "Built-in sensors" and "Serial number" below |
| `{"ev":"pad","n":0-15,"on":bool}` | Pad down / up |
| `{"ev":"key","name":"PLAY","on":bool}` | Face or shoulder key |
| `{"ev":"knob","k":"tone"|"decay"|"fx","v":0-1,"t":target,"mapped":bool}` | A knob moved enough to matter. `t` is the target. `mapped` is true when the project assigned the job. Older boxes omit both fields |
| `{"ev":"swipe","dir":"up"}`, `{"ev":"shake"}`, `{"ev":"tap"}` | Gestures |
| `{"s":{"tilt":[x,y],"prox":0-1,"light":0-1,"knobs":[a,b,c]}}` | 20 times a second, only while watching |
| `{"step":n,"pattern":p}` | Each beat step, only while watching |
| `{"screen":{"view":{...},"splash":null}}` | The OLED changed, only while watching, at most 5 times a second. See "The screen" below |
| `{"beat":"tempo"|"patterns"|"current"|"playing"|"queued"|"chain"}` | Beat data changed on the box (STEP mode, LIVE, swipe, a chain made by holding PATTERN) while watching. The app's copy of the beat is stale after one of these until it sends `dump` |
| `{"err":{"hook","line","text"}}` | A team hook (or my_box.py import) crashed; `line` is in my_box.py |
| `{"log":"..."}` | Engine notices (missing sensor, project problems) |
| `{"ack":path,"ok":bool,"error":str|null}` | Reply to a `set` |
| `{"project":{...}}` | Reply to `dump`: the live project including beat edits made on the box |
| `{"saved":bool}` | Reply to `save` |
| `{"recorded":name,"ok":bool,"error":str|null}` | Reply to `record`: the sound from the box mic is in `/sounds/<name>.wav` (22,050 Hz, quiet cut from both ends) |
| `{"heard":{"sound","recipe","beat","at","volume","echo","dirt","pad"}}` | Only from the pretend box in the page (`firmware/sim/web.py`): a sound it just played, for the page to play. `dirt` is `{"drive","crush"}`, 0 to 1 each (`fx.drive` and `fx.crush`). `pad` is there when a hold sound plays from a pad press. A real box never sends it |
| `{"let_go":{"pad" or "sound","at"}}` | Only from the pretend box: held notes end. `{"pad": n}` when pad n comes up; `{"sound": name}` on `sound.stop()`. The page fades them over the sound's `release_ms`. A real box never sends it |

### Built-in sensors

`sensors` lists the built-in sensors that answered when the engine started: `"motion"` (tilt, shake, tap) and
`"hand"` (swipes, hand distance, colour). It is `[]` on a box with neither fitted, and on the pretend box. An older
box sends no `sensors` field: the app treats that as "not known" and acts as if both are there. With the field, the
app checks mission 4 without a sensor on a box that has none, and the Moves and Hand sections say the box lacks it.

### Serial number

`serial` is the box's permanent number, `"313-001"` to `"313-999"`, burned into the chip when the box is flashed
(`docs/flashing.md`). It is `null` on a box with none and on the pretend box. An older box sends no `serial` field, which
the app treats as `null`. The Box page shows it.

## App -> box

| Message | Effect |
| --- | --- |
| `{"cmd":"hello"}` | Box re-sends hello |
| `{"cmd":"watch","on":true}` | Start / stop the sensor and step stream |
| `{"set":"sounds.kick.decay_ms","v":300}` | Change one setting live (no restart). Paths as in `project.json`; `beat.tempo`, `beat.swing`, `beat.current`, `beat.patterns.<i>.<sound>` = "x...x..." |
| `{"cmd":"play","sound":"kick"}` | Audition a sound |
| `{"cmd":"beat","action":"play"|"stop"}` | Transport |
| `{"cmd":"pad","n":3,"sound":"clap"}` | Assign a pad |
| `{"cmd":"dump"}` | Box replies with `{"project":...}` |
| `{"cmd":"record","name":"clap2"}` | Record 2 s from the box mic to `/sounds/<name>.wav` (lowercase letters, numbers, `_`, up to 24). The engine and the speaker pause while it records, then it takes about a second to save |
| `{"cmd":"save"}` | Box writes its live project to `/project.json` (same as holding SHIFT + PLAY for half a second) |

A `set` is refused (`ack` with `ok:false` and a plain `error`) when the path does not exist, so a typo can't grow
the file, or when the value is the wrong kind or out of range: text where a number goes, a tempo of 500, a sound
name the project does not have. A refused set changes nothing. `lib/box/validate.py` holds the rules, the same ones
the box applies when it loads `project.json`. Setting `wave` to `clip` before `clip` is allowed, because the two
arrive as two messages.

When the app gets an `ack` with `ok:false` it shows the error, sends `{"cmd":"dump"}`, and copies the box's value for
that path into its own project (`app/src/project/adopt.ts`), so a later Save to box can't write the refused value.

Any other command with a wrong kind of field (`pad` with `n: "x"`, `play` with no sound name) is dropped and the box
sends a `log` line saying what it wanted. A command that fails inside the box is logged and dropped too, so the
engine keeps running. `set` always gets its `ack`, even then.

## Saving files (raw REPL)

`app/src/serial/rawRepl.ts`. Ctrl-C (twice) stops the engine, a key enters the REPL, Ctrl-A enters raw mode.
Each file is written to `<path>.tmp` in base64 chunks, size-checked, then renamed over `<path>`. Ctrl-B leaves raw
mode and Ctrl-D soft-reboots, which restarts the engine (boot.py does not rerun). Takes about a second for a
small file. This works because boot.py hid the USB drive and remounted the filesystem writable.

If this proves too slow or fragile, CircuitPython can expose a second CDC channel (`usb_cdc.enable(data=True)` in
boot.py) for the live link, at the cost of a second device pick in Chrome.

## Pretend box only: hands

The pretend box (`firmware/sim`) also takes `{"hand": ...}` lines, so the app's picture of the box can be pressed. `sim/serial.py` handles them before
the engine sees them; a real box never gets one. The app sends them only on a pretend-box connection.

| Message | Effect |
| --- | --- |
| `{"hand":{"pad":0-15,"on":bool}}` | Press or release a pad. The engine sends the usual `pad` events |
| `{"hand":{"key":"PLAY","on":bool}}` | Press or release a face or shoulder key (SOUND PATTERN TEMPO STEP MUTE PLAY SHIFT LIVE) |
| `{"hand":{"knob":0-2,"v":0-1}}` | Turn a knob (TONE, DECAY, FX) |

Anything else is ignored.

## The screen

While the app watches, the box sends the picture of its OLED, so the app can draw what the 128 x 64 screen shows. It is sent as soon as the app starts watching, then only when the screen changes, at most 5 times a second. While the beat plays it goes right after a step, like the OLED itself. A box with no screen fitted sends nothing. The pretend box sends the same message the same way.

```json
{"screen":{"view":{"label":["PAT 1","inv"],"note":"","marks":{"shift":false,"hook":false},"grid":"MDDDDDDDDDDDDDDD","row":[1,0,0,0,1,0,0,0,1,0,0,0,1,0,0,0],"take":null},"splash":null}}
```

`view` is what the screen shows, as data. The app draws it with the same pixel font as the box (`docs/box-ux.md`, section B).

- `label` is the left strip, `[text, style]`: up to 6 characters, `style` is `plain` or `inv`. Empty text on the home screen.
- `note` is a reply under the label, up to 6 characters.
- `marks` turn on the S mark (`shift`) and the `!` mark (`hook`).
- `grid` has one letter per pad, pad 1 (bottom left) first: `B` blank, `D` dot, `O` outline, `S` solid, `M` mark, `H` hole, `C` centre, `X` muted, `P` plus.
- `row` has one number per step: 1 has a hit, 4 is the playhead. Add them together.
- `take` is `null`, or a takeover over the whole screen: `{"label","value","arrow","style","bar","glitch"}`. `label` and `value` are up to 10 characters. `arrow` is `""`, `"<"` or `">"`. `style` is `plain` or `inv` (an error). `bar` is `null`, or 0 to 1 for the save bar. `glitch` shifts the text for one frame.

`splash` is always `null`: the app plays the boot animation from its own copy of `splash.bin`. An older pretend box sent another shape of `view`, or `top`, `big` and `steps`; the app ignores those and shows the home grid.
