// The seven missions and how the app checks them. Every check is a plain function of what the app already knows,
// so teams never have to press a "done" button. Spec: docs/spec.md.
import { countSteps } from '../project/pattern';
import type { Project } from '../project/types';
import { isBlank } from '../project/logo';
import { isMapped } from '../project/options';

const PAD_COUNT = 16;
const STEPS_GOAL = 8;       // mission 3: a pattern with this many steps on
const TILT_MOVED = 0.5;     // how far tilt or hand distance must move to count as "used"

export interface MissionState {
  project: Project;
  starter: Project;
  code: string;
  starterCode: string;
  padsSeen: number[];          // pads pressed on the real box this session
  knobMoved: boolean;
  sensorMoved: boolean;        // a tilt, shake, tap, swipe or hand event arrived
  savedToBox: boolean;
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

const hasTeamSoundOnPad = (s: MissionState) =>
  s.project.pads.some((name) => name && !(name in s.starter.sounds));

// The box ships with a beat, so only a pattern the team changed counts.
const isTeamPattern = (s: MissionState, pattern: Record<string, string>) =>
  !s.starter.beat.patterns.some((p) => JSON.stringify(p) === JSON.stringify(pattern));

const bestPattern = (s: MissionState) =>
  Math.max(0, ...s.project.beat.patterns.filter((p) => isTeamPattern(s, p)).map(countSteps));

// Tilt and hand distance change a sound; shake and swipes change the beat, so they are not enough here.
const sensorMapped = (p: Project) => isMapped(p.moves.tilt_x) || isMapped(p.moves.tilt_y) || isMapped(p.hand.distance);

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
    done: (s) => hasTeamSoundOnPad(s) && s.savedToBox,
    hint: (s) => (hasTeamSoundOnPad(s) ? 'Press Save to box.' : 'Make a new sound and give it a pad.'),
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
    goal: 'Use a knob and a sensor to change a sound.',
    done: (s) => s.knobMoved && s.sensorMoved && sensorMapped(s.project),
    hint: (s) =>
      !sensorMapped(s.project) ? 'Pick what a tilt or your hand changes.' : !s.knobMoved ? 'Turn a knob.' : 'Move the box or your hand.',
  },
  {
    id: 5,
    title: 'Build with AI',
    goal: 'Run your own hook, and use an AI answer.',
    done: (s) => s.hookRan && s.code !== s.starterCode && s.aiAnswersUsed >= 1,
    hint: (s) =>
      s.aiAnswersUsed < 1 ? 'Ask the helper and accept an answer.' : s.code === s.starterCode ? 'Change my_box.py.' : 'Press Run on box.',
  },
  {
    id: 6,
    title: 'Your product',
    goal: 'Choose a starting point for your product.',
    done: (s) => s.project.personality !== s.starter.personality,
    hint: () => 'Pick a starting point on the Box page.',
  },
  {
    id: 7,
    title: 'Demo ready',
    goal: 'Name, pixel logo and demo lock are set, and saved.',
    done: (s) =>
      s.project.screen.boot_text !== s.starter.screen.boot_text &&
      !isBlank(s.project.screen.logo) &&
      s.project.demo_lock === true &&
      s.savedToBox,
    hint: (s) => {
      if (s.project.screen.boot_text === s.starter.screen.boot_text) return 'Write your brand name in Controls, then Screen.';
      if (isBlank(s.project.screen.logo)) return 'Draw a pixel logo in Controls, then Screen.';
      if (s.project.demo_lock !== true) return 'Turn on the demo lock on the Box page.';
      return 'Press Save to box.';
    },
  },
];

export function doneIds(s: MissionState): number[] {
  return MISSIONS.filter((m) => m.done(s)).map((m) => m.id);
}

/** The first mission that is not done yet, or null when all seven are. */
export function nextMission(s: MissionState): Mission | null {
  return MISSIONS.find((m) => !m.done(s)) ?? null;
}
