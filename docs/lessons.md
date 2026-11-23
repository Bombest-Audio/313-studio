# D-Hack lesson plan

Open [313 Box Lab](../app/public/lessons/index.html) from **Lessons** in Studio, or send teams to `/lessons/index.html` on the event site. It works as a separate tab while teams build in Studio. Everyone uses the main track. The optional audio lab is for sound leads, tech leads, and anyone who wants to go deeper.

## Event schedule

Saturday, December 5, 2026 at Western International High School in Detroit. The D-Hack 2026 kickoff deck gives the public day blocks below. The November 11 committee notes put Jeff's idea-to-code workshop first and Thomas's code-to-hardware workshop second. Other instructors cover website, marketing, and the Lean Canvas and pitch. Keep those sessions on the event team's schedule. The 3:30 check and 5:30 freeze are 313 Studio checkpoints within the build sprint.

| Time (Detroit) | Activity |
|---|---|
| 8:00 a.m. | Breakfast and check-in |
| 9:00 a.m. | Opening and theme |
| 9:30 a.m. | Teamwork and ideation |
| 11:00 a.m. | Programming and technical workshops in the Main Lab |
| 1:00 p.m. | Lunch |
| 2:00 p.m. | Development and testing sprint |
| 3:30 p.m. | 313 Studio working-feature check and add-on sensors |
| 5:30 p.m. | 313 Studio project freeze |
| 6:00 p.m. | Submissions and pitches |
| 8:00 p.m. | Closing |

See the [event listing](https://www.accelerate4kids.org/event-details/d-hack-2026) and the [313 Studio mission spec](spec.md#missions-the-app-walks-teams-through-these).

## Run the all-team track

These are proposed lesson lengths within the agreed day blocks. The two technical workshops take 90 minutes of guided work plus a five-minute handoff. That leaves 25 minutes in the 11:00-1:00 block for setup delays, help, or any other instruction the event team schedules. Follow the onsite lead if the order or working time within a block changes.

| Proposed slot | Lesson | Lead and handoff |
|---|---|---|
| 9:30-9:40 | [Pick your roles](../app/public/lessons/team-kickoff.html), 10 min | Give each team one [community card](community-card.md). Everyone names the audience, the first feature, and their own job. The product lead keeps the card. |
| 11:00-11:25 | [Turn an idea into a test](../app/public/lessons/team-idea.html), 25 min | Jeff uses his own idea-to-code example. Teams carry one rule and two tests into Thomas's workshop. His handout remains the source for the code example. |
| 11:25-11:30 | Change over, 5 min | Open Studio and hand one box and a data cable to each team. Put the roles and test where everyone can see them. |
| 11:30-11:55 | [Connect and make a sound](../app/public/lessons/team-sound.html), 25 min | The tech lead connects. Everyone plays pads. The sound lead makes a sound and another teammate plays it after saving. Missions 1 and 2. |
| 11:55-12:15 | [Make a beat and a move](../app/public/lessons/team-beat.html), 20 min | The sound lead edits the pattern. A partner tests a mapped knob or an available sensor and explains what it changes. Missions 3 and 4. |
| 12:15-12:35 | [Try one change in code](../app/public/lessons/team-code.html), 20 min | The tech lead and a partner change a screen message with the team's AI chat: copy the prompt, paste back the code, read the changes, accept. The rest of the team predicts the result and one person verifies it on the box. Mission 5. |
| 12:35-1:00 | Help and schedule buffer, up to 25 min | Use this time for any incomplete hardware or AI checks. Stop at lunch. |
| 2:00-2:10 | [Start the sprint](../app/public/lessons/team-demo.html), 10 min | The product lead reads back the audience and first feature. The team picks a starting point and names an owner and tester. Mission 6. |
| 3:30 | Check a working feature | Give the box to someone who did not build the feature. Have them try it once. The team fixes one issue or keeps the working version. |
| 5:15-5:30 | Rehearse and freeze, 15 min | The story lead runs a 60-second rehearsal. Test the demo after saving with Demo lock, then export the project and any AI log. Mission 7. |
| 6:00 | Submit and pitch | Follow the event team's instructions. Put the exported files and the working box within reach. |

Before students arrive, put the lesson link where teams can open it before connecting. Check access to Studio, each team's AI chat account (set up by the organizers), and a data cable per box. The app has no AI of its own: teams copy its prompt into their AI chat, paste back only the code block, read the changes, and accept or go back. Have teams use the virtual box while a mentor works on the cable or sensor. Run the hook by hand if AI is unavailable. Resume the live and AI-dependent mission checks when service returns. If workshop time is short, keep one working sound, one edited pattern, and one hook test as the handoff into the sprint.

## Run the optional advanced audio lab

Use [From pad to speaker](../app/public/lessons/advanced.html) as a 25-minute guided lab or a self-paced lesson. If an instructor and space are available, propose a slot after the 3:30 working-feature check so teams can keep building. Attendance is optional and the exact slot is pending. Ask attendees to tell their team where they are going and bring back one finding they can use. The rest of the team continues its sprint. The lab runs in the browser with headphones or a quiet speaker and uses simulations. Nobody needs to change the box firmware.

| Minutes | Activity and check |
|---|---|
| 0-3 | Find the flat section in the wave and point to the jump when sound returns. |
| 3-9 | Trace a pad hit from Python to the speaker. Compare the same kick with Pitch drop at 2 and 0. Describe how its start changes. |
| 9-16 | Fire the 27 ms cleanup at 23 ms and 46 ms, with automatic repeats off. Explain why one gives the box more time to fill the next block. |
| 16-22 | Compare 23 ms and 46 ms timing at the same tempo. Explain why the size that sounds steadier may pop during a long job. |
| 22-25 | Report one observation, what it means for the demo, and one test the team can run. |

The other audio pages cover memory, cleanup, sound generation, debugging, and more ideas with AI. Use them as extensions after the guided lab or browse them later.

## Instructor slides and student demos

For the 10-minute kickoff, use only the roles and community card slides during the activity. Use the links in the [lesson hub](../app/public/lessons/index.html) to open the kickoff, hardware, sprint, and pitch
decks. For the hardware workshop, use the connect and sound, beat and moves, and code decks as three parts of
one workshop. Jeff uses his own deck for idea to code. Use the advanced deck with the guided lab. The later slides
are reference material. Arrow keys change slides, N opens notes, and F opens full screen.

The three new demos let students [edit a beat grid](../app/public/lessons/beat-grid.html),
[try a knob or tilt mapping](../app/public/lessons/mapping.html), and [see when hooks run](../app/public/lessons/hooks.html).
See the [deck plan](day-lessons-plan.md) for the images and teaching notes.

## Maintain the lessons

The plain HTML pages share `lesson.css` and `lesson.js`. Add pages to the matching track in `lesson.js` and update `app/test/lessons.test.ts`. Keep each animation's model runnable without a page. Check measured numbers against [Phase 1](research-phase1.md) and [Phase 2](research-phase2.md). Check every student code example against the [Box API](box-api.md). Use short sentences and familiar words for ages 14-18.
