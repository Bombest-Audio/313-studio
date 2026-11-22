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
`ASK_GLOBAL_LIMIT` (default 800). The day ends at midnight in Detroit. An ask that gets no answer is given back. To change
a limit during the event with no redeploy, set the Redis key `313studio:production:config:team_limit` or
`313studio:production:config:global_limit` to a whole number. To stop someone flooding the helper with requests, add a
rate limit rule for `/api/ask` in the Vercel firewall (WAF).

## Pre-event test (one fleet Chromebook + one real box)
- [ ] Connect; box shows as "313 Box" in the picker
- [ ] Pads light in the app; change a sound live; Save to box; power-cycle; still saved
- [ ] Record from the Chromebook mic and play it on the box
- [ ] Type a team code, ask the helper for a change, accept the diff, Run
- [ ] Wi-Fi off: the helper says so in plain words and Copy prompt still works
- [ ] Turn Wi-Fi off and reopen the app
- [ ] Every Chromebook has a USB-C port that carries data; spare USB-C cables packed
- [ ] code.circuitpython.org bookmarked as the fallback editor (hold MUTE at power-on to show the drive)
