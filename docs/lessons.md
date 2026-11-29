# D-Hack lesson plan

Open [313 Box Lab](../app/public/lessons/index.html) from **Lessons** in Studio, or send teams to `bom.best/313-studio/lessons/index.html`. It works as a separate tab while teams build in Studio. The optional audio lab is open to any interested teammate.

## Event schedule

Saturday, December 5, 2026, in Detroit. The 9:30 kickoff runs for 15 minutes. The MC hands the room to Mohammad for the theme and day plan. Thomas and Jeff then give a box introduction of about six minutes. Teams choose three leads together in the room.

At 11:30, three tracks run at the same time. Only the matching lead attends each track. Thomas and Jeff teach Programming. Other instructors teach Marketing and Digital Entrepreneurship from their own material. A team that cannot send three people asks an organizer for notes from the track it misses. After lunch, leads teach their team what they learned.

| Time (Detroit) | Activity |
|---|---|
| 8:00 a.m. | Breakfast and check-in |
| 9:30-9:45 a.m. | Kickoff, theme, box introduction and lead choice |
| 11:30 a.m.-1:00 p.m. | Three parallel tracks |
| 1:00 p.m. | Lunch |
| After lunch | Leads teach their teams |
| 2:00 p.m. | Development and testing sprint |
| 3:30 p.m. | Working-feature check |
| 5:15 p.m. | Brand and pitch |
| 5:30 p.m. | Project freeze |
| 6:00 p.m. | Submissions and pitches |
| 8:00 p.m. | Closing |

## Programming track

Workshop 1 uses the virtual box only. Save hardware for the Hardware and code session. The 12:40 to 1:00 block gives time for questions and recovery. The Marketing and Digital Entrepreneurship instructors bring their own material. Their repo slots name the tracks only.

| Slot | Deck and student page | Lead and handoff |
|---|---|---|
| 9:30-9:45 | [Kickoff deck](../app/public/lessons/decks/kickoff.html), 3 core slides, 15 min. [Meet your leads](../app/public/lessons/team-kickoff.html) | MC to Mohammad for theme and day. Thomas and Jeff introduce the box. Teams choose leads and start the paper community card. |
| 11:30-11:55 | [Virtual box workshop deck](../app/public/lessons/decks/workshop-1.html), 5 core slides, 25 min. [Start on the virtual box](../app/public/lessons/team-sound.html) | Programming lead tours the controls, compares drums and synth notes, makes a sound and changes a beat. |
| 11:55-12:15 | [Sound basics deck](../app/public/lessons/decks/workshop-2.html), 7 core slides, 20 min. [Learn sound basics](../app/public/lessons/team-beat.html) | Programming lead learns tone, pitch, length, step, pattern, tempo and swing, then maps a knob to pitch. |
| 12:15-12:40 | [Hardware and code deck](../app/public/lessons/decks/workshop-3.html), 7 core slides, 25 min. [Connect hardware and change code](../app/public/lessons/team-code.html) | Programming lead plugs in a real box, saves the project and tests one AI helper code change. |
| 12:40-1:00 | Questions and buffer, 20 min | Finish a save or test. Stop for lunch at 1:00. |
| 11:30-1:00 | Marketing track | Marketing lead attends the instructor's session. |
| 11:30-1:00 | Digital Entrepreneurship track | Digital Entrepreneurship lead attends the instructor's session. |
| 2:00-2:10 | [Sprint deck](../app/public/lessons/decks/sprint.html), 5 core slides, 10 min. [Build, rehearse, and pitch](../app/public/lessons/team-demo.html) | Leads teach their teams. Choose one feature, an owner and a tester. |
| 3:30 | Check a working feature | Someone who did not build the feature tries it once. |
| 5:15-5:30 | [Brand and pitch deck](../app/public/lessons/decks/pitch.html), 6 core slides, 15 min. [Build, rehearse, and pitch](../app/public/lessons/team-demo.html) | Name, logo, pitch lines, rehearsal and export. |
| 5:30 | Freeze | Save the project and stop editing. |
| 6:00 | Submit and pitch | Follow the event team's instructions. |

Instructors use [Run the day](../app/public/lessons/host/index.html) for the room schedule and help sheets. The virtual box may take a minute to load the first time. Open it on each Chromebook while online. Hardware modules still need testing on the P5 board.

## Run the optional advanced audio lab

Use [From pad to speaker](../app/public/lessons/advanced.html) as a 25-minute guided lab or a self-paced lesson. If an instructor and space are available, propose a slot after the 3:30 working-feature check so teams can keep building. Attendance is optional and the exact slot is pending. Ask attendees to tell their team where they are going and bring back one finding they can use. The rest of the team continues its sprint. The lab runs in the browser with headphones or a quiet speaker and uses simulations. Nobody needs to change the box firmware.

| Minutes | Activity and check |
|---|---|
| 0-3 | Find the flat section in the wave and point to the jump when sound returns. |
| 3-9 | Trace a pad hit from Python to the speaker. Compare the same kick with Pitch at its lowest and its highest. Describe how its start changes. |
| 9-16 | Fire the 27 ms cleanup at 23 ms and 46 ms, with automatic repeats off. Explain why one gives the box more time to fill the next block. |
| 16-22 | Compare 23 ms and 46 ms timing at the same tempo. Explain why the size that sounds steadier may pop during a long job. |
| 22-25 | Report one observation, what it means for the demo, and one test the team can run. |

The other audio pages cover memory, cleanup, sound generation, debugging, and more ideas with AI. Use them as extensions after the guided lab or browse them later.

## Instructor slides and student demos

Use the links in the [lesson hub](../app/public/lessons/index.html) to open the kickoff, programming, sprint and pitch decks. Workshop 1 is virtual. Sound basics follows. Hardware and code comes last. Use the advanced deck with the guided lab.

Each deck has a **core path** that fits its slot in the table above. It stops at the slide that says Extra slides. The
slides after that have no place in the timing: use them to answer a question or fill spare time. The bar at the bottom
counts the core slides. Press T to start the timer. It shows the time left in the slot, the minutes for this slide, and
whether the talk is on time, ahead or behind. A reload keeps the timer, and Reset timer clears it.

Arrow keys change slides, N opens the notes, and F opens full screen. The notes cover part of the slide. Open the same
deck on a second laptop with the notes showing, and read from that. Every core slide has the same six note parts:

| Part | What it holds |
|---|---|
| TIME | Minutes for this slide. They add up to the slot. |
| SAY | The words to read out, word for word. |
| DO | The exact clicks, on the projector. Words in quotes are the app's own labels. |
| EXPECT | What the room should see before the next slide. |
| IF NOT | The quick fix, and when to move on. |
| CUT | The short version when the timer says behind. |

The demos let students [edit a beat grid](../app/public/lessons/beat-grid.html) and [see when hooks run](../app/public/lessons/hooks.html). The
[mapping](../app/public/lessons/mapping.html) and hooks demos also show moves the event boxes cannot make, so the core
path does not open them.
See the [deck plan](day-lessons-plan.md) for the images and teaching notes.

## Maintain the lessons

The plain HTML pages share `lesson.css` and `lesson.js`. Add pages to the matching track in `lesson.js` and update `app/test/lessons.test.ts`. That test checks that each deck's core minutes add up to its slot here, that every core slide has the six note parts, and that the labels in DO and IF NOT are in the app. Keep each animation's model runnable without a page. Check measured numbers against [Phase 1](research-phase1.md) and [Phase 2](research-phase2.md). Check every student code example against the [Box API](box-api.md). Use short sentences and familiar words for ages 14-18.
