# 313 Studio

Program the 313 Box from a Chromebook: design sounds, build beats, map the knobs and sensors, then open the code.
Built for D-Hack 2026 (M.I.C.: Music Impact Community).

```
app/                 Web app (PWA): Vite + TypeScript + Preact, talks to the box over Web Serial
firmware/CIRCUITPY/  The 313 engine (CircuitPython) and starter files, copied onto each box
firmware/tests/      CPython tests for the engine's hardware-free logic
docs/                Spec summary, box API, live-link protocol, project format, build plan, Chromebook setup
.claude/             Claude Code commands and permissions for this repo
CLAUDE.md            Context for Claude Code
```

## Quick start

```sh
python3 -m unittest discover -s firmware/tests      # engine logic
cd app && npm install && npm test && npm run dev    # app at http://localhost:5173 in Chrome
```

No box yet? Choose **Use the virtual box** on the connect screen.

## Put the engine on a box

See `firmware/README.md`: flash CircuitPython for `waveshare_rp2350_plus`, hold MUTE so the drive shows, copy
`firmware/CIRCUITPY/` across, install the libraries in `firmware/requirements.txt`, power-cycle.

## Deploy the app

`npm run build` writes a static site to `app/dist`. Host it on any static host with HTTPS (GitHub Pages, Cloudflare
Pages, Netlify). Web Serial and the offline service worker need HTTPS or localhost. Give the final address to
whoever manages the A4K Chromebooks (`docs/chromebook-setup.md`).
