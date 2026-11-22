# Chromebook setup (A4K-owned Chromebooks)

On an unmanaged Chromebook nothing needs changing: the first Connect shows Chrome's device picker. On one enrolled
in a Google Admin console, these decide whether 313 Studio works:

| Setting | Set it to | Why |
| --- | --- | --- |
| `DefaultSerialGuardSetting` | unset, or 3 (ask) | 2 blocks every site from USB serial |
| `SerialAskForUrls` | the app's address | Allows the picker for our site even if serial is blocked elsewhere |
| Force-installed web apps | the app's address | 313 Studio on every shelf, opens with no Wi-Fi |

The AI helper needs the app's own address to reach `/api/ask` (same address, so no extra allow-list entry). Students
need no Google or AI accounts. Each team types the code from its mentor card into Box > AI helper team code.

Make the card codes with `node app/scripts/team-codes.mjs 16` and paste its `TEAM_CODES=` line into Vercel. The
helper refuses to run with codes shorter than 8 characters. A wrong code never blocks a right one, so a mentor can
let a team try again as often as it needs. Each team gets `ASK_LIMIT` asks per day (default 60) and the whole event gets
`ASK_GLOBAL_LIMIT` (default 400). Setting either to 0 turns the helper off, and students see that it is off. The day ends at midnight in Detroit. An ask is given back only when the model certainly did not run (the service refused it before answering). A timeout or a cut-off reply still counts. To change
a limit during the event with no redeploy, set the Redis key `313studio:production:config:team_limit` or
`313studio:production:config:global_limit` to a whole number. To stop someone flooding the helper with requests, add a
rate limit rule for `/api/ask` in the Vercel firewall (WAF). That rule is the only defence against a flood: a wrong code
costs no counter, and guessing a code is not realistic (32^8 possibilities each).

Worst-case spend per day, with these assumptions (change them if the price or the sizes differ): the model costs $5 per
million input tokens and $25 per million output tokens (check the current price before the event); every ask is at the
limit, about 14,000 input tokens (a 30,000 character file plus the rules) and 8,000 output tokens (the reply budget).
That is $0.07 in plus $0.20 out, about $0.27 per ask, so 400 asks is about $108 and one team's 60 asks about $16. A
typical ask (a small file, a short reply) is closer to $0.05. Prompt caching is switched on for the rules, but they are
shorter than the model's minimum cacheable length today, so count no saving from it.

## Pre-event test (one fleet Chromebook + one real box)
- [ ] Connect; box shows as "313 Box" in the picker
- [ ] Pads light in the app; change a sound live; Save to box; power-cycle; still saved
- [ ] Record from the Chromebook mic and play it on the box
- [ ] Type a team code, ask the helper for a change, accept the diff, Run
- [ ] Wi-Fi off: the helper says so in plain words and Copy prompt still works
- [ ] Turn Wi-Fi off and reopen the app
- [ ] Every Chromebook has a USB-C port that carries data; spare USB-C cables packed
- [ ] code.circuitpython.org bookmarked as the fallback editor (hold MUTE at power-on to show the drive)
- [ ] After any rehearsal or test on a fleet Chromebook, clear the app's site data (Chrome settings, Privacy and
      security, Site data, the app's address, Delete). The app keeps the project, code, AI log and earned missions on
      the Chromebook, and earned missions never untick, so a tested Chromebook would start the event with missions
      done and "Start from nothing" already open.
