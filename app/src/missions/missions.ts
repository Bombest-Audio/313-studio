// The seven missions and how the app checks them. Every check is a plain function of what the app already knows,
// so teams never have to press a "done" button. Spec: docs/spec.md.
import { countSteps, patternKey } from '../project/pattern';
import type { Project } from '../project/types';
import { isBlank } from '../project/logo';
import { findTarget, isMapped } from '../project/options';
import { hasNoSensors, lacksSensor, type Sensor } from '../project/sensors';
import { briefOf, pitchWho } from '../project/brief';

const PAD_COUNT = 16;
export const STEPS_GOAL = 8;       // mission 3: a pattern with this many steps on
const TILT_MOVED = 0.5;     // how far tilt or hand distance must move to count as "used"

export interface MissionState {
  project: Project;
  starter: Project;            // the team's own box as it starts (starterFor), not always the drum machine
  code: string;
  starterCode: string;
  padsSeen: number[];          // pads pressed on the real box this session
  knobTargets: Partial<Record<keyof Project['knobs'], string>>;  // what each knob controlled when it was turned
  sensorMoved: boolean;        // a tilt, shake, tap, swipe or hand event arrived
  sensors?: Sensor[] | null;   // built-in sensors the box reported; null or missing when not known (then both count)
  soundSaved: boolean;         // a save reached the box with a team sound on a pad; picking a box is a save too, without one
  demoSaved: boolean;          // the current demo fields reached the box in a successful save
  hookRan: boolean;            // my_box.py ran on the box without an error
  aiAnswersUsed: number;
}

/** True when a sensor reading shows the box was tilted a lot or a hand was close. */
export function sensorWasUsed(s: { tilt: [number, number]; prox: number }): boolean {
  return Math.abs(s.tilt[0]) > TILT_MOVED || Math.abs(s.tilt[1]) > TILT_MOVED || s.prox > TILT_MOVED;
}

export interface Mission {
  id: number;
  title: string;
  goal: string;
  done: (s: MissionState) => boolean;
  /** What is still missing, in words for a student. */
  hint: (s: MissionState) => string;
}

/** True when a pad holds a sound that the team's box did not start with. */
export const teamSoundOnPad = (project: Project, starter: Project) =>
  project.pads.some((name) => !!name && !Object.hasOwn(starter.sounds, name));

// Every box starts with a beat, so only a pattern the team changed counts.
const bestPattern = (s: MissionState) => teamSteps(s.project, s.starter);

/** Steps in the busiest pattern the team changed. */
export function teamSteps(project: Project, starter: Project): number {
  const shipped = new Set(starter.beat.patterns.map(patternKey));
  return Math.max(0, ...project.beat.patterns.filter((pattern) => !shipped.has(patternKey(pattern))).map(countSteps));
}

// Tilt and hand distance change a sound; shake and swipes change the beat, so they are not enough here.
// The card is filled when all three fields have text. The pitch is three lines, all needed for a 60 second pitch.
const filled = (...lines: string[]) => lines.every((t) => t.trim() !== '');
const cardFilled = (p: Project) => { const b = briefOf(p); return filled(b.community, b.person, b.need); };
const pitchFilled = (p: Project) => { const b = briefOf(p); return filled(pitchWho(b), b.pitch.problem, b.pitch.sound); };

// A brand name the team wrote: not the starter's, and not blank (the toolkit starts with no boot text).
const hasBrandName = (s: MissionState) =>
  String(s.project.screen.boot_text ?? '').trim() !== '' && s.project.screen.boot_text !== s.starter.screen.boot_text;

/** The values that must be saved together for Brand and pitch. */
export function demoDetails(project: Project): string {
  const brief = briefOf(project);
  return JSON.stringify([project.screen.boot_text, project.screen.logo, project.demo_lock === true,
    pitchWho(brief), brief.pitch.problem, brief.pitch.sound]);
}

const sensorMapped = ({ project: p, sensors = null }: MissionState) =>
  (!lacksSensor(sensors, 'motion') && (isMapped(p.moves.tilt_x) || isMapped(p.moves.tilt_y))) ||
  (!lacksSensor(sensors, 'hand') && isMapped(p.hand.distance));

// A box that said it has neither built-in sensor. Not known (an older box) keeps the sensor rule.
const noSensors = (s: MissionState) => hasNoSensors(s.sensors ?? null);

// Without sensors a team makes it move by changing what a knob does: a knob set to a sound setting (not the beat)
// that is not the one it had in the starter.
const KNOB_NAMES = ['tone', 'decay', 'fx'] as const;
const remappedKnobs = (s: MissionState) => KNOB_NAMES.filter((knob) => {
  const { target, min, max } = s.project.knobs[knob];
  return target !== 'none' && !target.startsWith('beat.') && !!findTarget(target) &&
    target !== s.starter.knobs[knob].target && min !== max;
});
const usedRemappedKnob = (s: MissionState) =>
  remappedKnobs(s).some((knob) => s.knobTargets[knob] === s.project.knobs[knob].target);
const turnedKnob = (s: MissionState) => Object.keys(s.knobTargets).length > 0;


export const MISSIONS: Mission[] = [
  {
    id: 1,
    title: 'Plug in and play',
    goal: 'Press all 16 pads on the box.',
    done: (s) => new Set(s.padsSeen).size >= PAD_COUNT,
    hint: (s) => `${new Set(s.padsSeen).size} of ${PAD_COUNT} pads seen. Press the rest on the box.`,
  },
  {
    id: 2,
    title: 'Your sound',
    goal: 'Put a sound you made on a pad and save it to the box.',
    done: (s) => teamSoundOnPad(s.project, s.starter) && s.soundSaved,
    hint: (s) => (teamSoundOnPad(s.project, s.starter) ? 'Press Save to box.' : 'Make a new sound and give it a pad.'),
  },
  {
    id: 3,
    title: 'Your beat',
    goal: 'Change a pattern so it has 8 or more steps.',
    done: (s) => bestPattern(s) >= STEPS_GOAL,
    hint: (s) => `${bestPattern(s)} of ${STEPS_GOAL} steps in a pattern you changed.`,
  },
  {
    id: 4,
    title: 'Make it move',
    goal: 'Use the box controls to change a sound.',
    done: (s) => (noSensors(s) ? usedRemappedKnob(s) : turnedKnob(s) && s.sensorMoved && sensorMapped(s)),
    hint: (s) => {
      if (noSensors(s)) {
        return !remappedKnobs(s).length
          ? 'This box has no motion or hand sensor. Make a knob change a new sound setting in Controls, then Knobs.'
          : remappedKnobs(s).every((knob) => knob === 'fx')
            ? 'Hold SHIFT and turn knob 3 on the box all the way down, then all the way up. Knob 3 alone is the volume.'
            : 'Turn that knob on the box all the way down, then all the way up.';
      }
      return !sensorMapped(s) ? 'Pick what a tilt or your hand changes.' : !turnedKnob(s) ? 'Turn a knob all the way down, then all the way up.' : 'Move the box or your hand.';
    },
  },
  {
    id: 5,
    title: 'Build with AI',
    goal: 'Run your own hook, and use an AI answer.',
    done: (s) => s.hookRan && s.code !== s.starterCode && s.aiAnswersUsed >= 1,
    hint: (s) =>
      s.aiAnswersUsed < 1 ? "On the Code page, paste an answer from your team's AI chat and accept the changes." : s.code === s.starterCode ? 'Change my_box.py.' : 'Press Run on box, then wait ten seconds.',
  },
  {
    id: 6,
    title: 'Your product',
    goal: "Fill in who it's for and pick your box.",
    // picked, not "personality changed": a team that stays on the drum machine finishes by clicking it
    done: (s) => cardFilled(s.project) && briefOf(s.project).picked,
    hint: (s) => (!cardFilled(s.project) ? 'On the Box page, fill in the three lines of your community card.' : 'On the Box page, click your box under Pick your box.'),
  },
  {
    id: 7,
    title: 'Brand and pitch',
    goal: 'Name, pixel logo, three pitch lines and demo lock are set, and saved.',
    done: (s) =>
      hasBrandName(s) &&
      !isBlank(s.project.screen.logo) &&
      s.project.demo_lock === true &&
      pitchFilled(s.project) &&
      s.demoSaved,
    hint: (s) => {
      if (!hasBrandName(s)) return 'Write your brand name in Controls, then Screen.';
      if (isBlank(s.project.screen.logo)) return 'Draw a pixel logo in Controls, then Screen.';
      if (!pitchFilled(s.project)) return 'Write your three pitch lines on the Box page.';
      if (s.project.demo_lock !== true) return 'Turn on the demo lock on the Box page.';
      return 'Press Save to box.';
    },
  },
];

export function doneIds(s: MissionState): number[] {
  return MISSIONS.filter((m) => m.done(s)).map((m) => m.id);
}

/** Done now, or done before on this Chromebook. A mission stays earned once done, so loading a new starting point
 *  (or changing a sound back) never takes a tick away. */
export function earnedIds(s: MissionState, earned: number[]): number[] {
  return [...new Set([...doneIds(s), ...earned])].sort((a, b) => a - b);
}

/** The first mission that is not done or earned yet, or null when all seven are. */
export function nextMission(s: MissionState, earned: number[] = []): Mission | null {
  return MISSIONS.find((m) => !earned.includes(m.id) && !m.done(s)) ?? null;
}
