# Chromebook setup (A4K-owned Chromebooks)

On an unmanaged Chromebook nothing needs changing: the first Connect shows Chrome's device picker. On one enrolled
in a Google Admin console, these decide whether 313 Studio works:

| Setting | Set it to | Why |
| --- | --- | --- |
| `DefaultSerialGuardSetting` | unset, or 3 (ask) | 2 blocks every site from USB serial |
| `SerialAskForUrls` | the app's address | Allows the picker for our site even if serial is blocked elsewhere |
| Force-installed web apps | the app's address | 313 Studio on every shelf, opens with no Wi-Fi |

Gemini must be allowed for whatever accounts students sign in with.

## Pre-event test (one fleet Chromebook + one real box)
- [ ] Connect; box shows as "313 Box" in the picker
- [ ] Pads light in the app; change a sound live; Save to box; power-cycle; still saved
- [ ] Record from the Chromebook mic and play it on the box
- [ ] Sign in to Gemini, paste a prompt pack, paste the answer back, Run
- [ ] Turn Wi-Fi off and reopen the app
- [ ] Every Chromebook has a USB-C port that carries data; spare USB-C cables packed
- [ ] code.circuitpython.org bookmarked as the fallback editor (hold MUTE at power-on to show the drive)
