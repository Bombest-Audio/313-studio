# Chromebook setup (A4K-owned Chromebooks)

On an unmanaged Chromebook nothing needs changing: the first Connect shows Chrome's device picker. On one enrolled
in a Google Admin console, these decide whether 313 Studio works:

| Setting | Set it to | Why |
| --- | --- | --- |
| `DefaultSerialGuardSetting` | unset, or 3 (ask) | 2 blocks every site from USB serial |
| `SerialAskForUrls` | the app's address | Allows the picker for our site even if serial is blocked elsewhere |
| Force-installed web apps | the app's address | 313 Studio on every shelf, opens with no Wi-Fi |

AI goes through each team's own AI chat account, which the organizers set up for the day. The app makes no AI call:
it copies a prompt, the team pastes it into its AI chat and pastes the answer back. So the AI chat site the organizers
use must be reachable on the fleet Chromebooks (allowed by any web filter, and signed in for each team). The app
itself needs only its own address. Students need no accounts in the app.

## Pre-event test (one fleet Chromebook + one real box)
- [ ] Connect; box shows as "313 Box" in the picker
- [ ] Pads light in the app; change a sound live; Save to box; power-cycle; still saved
- [ ] Record from the Chromebook mic and play it on the box
- [ ] On the Code page, copy a prompt into the team's AI chat, paste the answer back, Show the changes, Accept, Run
- [ ] Same for a sound on the Sounds page: copy the sound prompt, paste the recipe, Add this sound
- [ ] The team's AI chat site opens and is signed in on every fleet Chromebook
- [ ] Turn Wi-Fi off and reopen the app
- [ ] Every Chromebook has a USB-C port that carries data; spare USB-C cables packed
- [ ] code.circuitpython.org bookmarked as the fallback editor (hold MUTE at power-on to show the drive)
- [ ] After any rehearsal or test on a fleet Chromebook, clear the app's site data (Chrome settings, Privacy and
      security, Site data, the app's address, Delete). The app keeps the project, code, AI log and earned missions on
      the Chromebook, and earned missions never untick, so a tested Chromebook would start the event with missions
      done and "Start from nothing" already open.
