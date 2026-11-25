# Pretend box

Runs the real 313 engine on your computer with fake hardware, so the app can be tried before a board arrives.

## Run it

```sh
python3 firmware/sim/serve.py
cd app && npm run dev
```

Open http://localhost:5173/?sim=ws://localhost:8313 in Chrome. The Connect button now joins the pretend box.

## In the app

The app's "Use the virtual box" button runs this same simulator inside the page, in Python compiled for the browser
(Pyodide). `web.py` is the part only the page uses: its clock, and a message for each sound so the page can play it.
Code: `app/src/sim/`. Nothing to start, and it works with no Wi-Fi once the app has loaded.

## What it checks

- Live-link messages, project loading, the beat, controls and team code (`my_box.py`) all run the real engine code.
- Saving files works through the same raw REPL steps the app uses on a real box.

## What it does not check

- Real timing, sound, the screen, pin wiring, the mic and the drive/lo-fi effect. Those need the board (`.claude/commands/bringup.md`).

## Safety

- Listens on 127.0.0.1 only, and only accepts pages from localhost.
- It never runs Python it is sent. `repl_script.py` accepts only the app's save scripts, and only inside a temp folder.
