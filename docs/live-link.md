# Live link: app <-> box protocol

One USB serial port (USB CDC, CircuitPython's console) carries three things:

1. **Console text**: whatever the box prints (engine logs, team `print()`s, tracebacks, the REPL prompt).
2. **Live-link messages**: single lines `@313 <json>` in both directions. Everything else is console text.
3. **Raw REPL sessions** for saving files (see Saving). Live-link parsing pauses during them.

Code: `firmware/CIRCUITPY/lib/box/link.py` (box) and `app/src/serial/link.ts` (app). Tests on both sides.

## Box -> app

| Message | When |
| --- | --- |
| `{"hello": {"engine", "format", "project", "sounds", "hooks", "usb_power", "addons"}}` | Engine start, and on `{"cmd":"hello"}` |
| `{"ev":"pad","n":0-15,"on":bool}` | Pad down / up |
| `{"ev":"key","name":"PLAY","on":bool}` | Face or shoulder key |
| `{"ev":"knob","k":"tone"|"decay"|"fx","v":0-1}` | A knob moved enough to matter |
| `{"ev":"swipe","dir":"up"}`, `{"ev":"shake"}`, `{"ev":"tap"}` | Gestures |
| `{"s":{"tilt":[x,y],"prox":0-1,"light":0-1,"knobs":[a,b,c]}}` | 20 times a second, only while watching |
| `{"step":n,"pattern":p}` | Each beat step, only while watching |
| `{"beat":"tempo"|"patterns"|"current"|"playing"}` | Beat data changed on the box (STEP mode, LIVE, swipe) while watching |
| `{"err":{"hook","line","text"}}` | A team hook (or my_box.py import) crashed; `line` is in my_box.py |
| `{"log":"..."}` | Engine notices (missing sensor, project problems) |
| `{"ack":path,"ok":bool,"error":str|null}` | Reply to a `set` |
| `{"project":{...}}` | Reply to `dump`: the live project including beat edits made on the box |
| `{"saved":bool}` | Reply to `save` |
| `{"recorded":name,"ok":bool,"error":str|null}` | Reply to `record`: 2 s from the box mic is in `/sounds/<name>.wav` |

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
| `{"cmd":"record","name":"clap2"}` | Record 2 s from the box mic to `/sounds/<name>.wav` (lowercase letters, numbers, `_`, up to 24). The engine pauses while it records |
| `{"cmd":"save"}` | Box writes its live project to `/project.json` (same as SHIFT + PLAY) |

Unknown paths are refused (`ack` with `ok:false`) so a typo can't grow the file.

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

## Pretend box only: the screen

The pretend box also sends the picture of its OLED, so the app can draw what the real 128 x 64 screen would show. The real box never sends this.

```json
{"screen":{"top":"PAT 1  120 BPM","big":"313 READY","steps":[true,false,false,false,true,false,false,false,true,false,false,false,true,false,false,false],"logo":null}}
```

`top` is the small line (up to 21 characters), `big` the large line (up to 10), `steps` the 16 step cells (the playhead counts as lit), and `logo` is `null` or 32 numbers, one per row of a 32 x 32 picture (left pixel in the top bit). The pretend box sends one when the screen changes.
