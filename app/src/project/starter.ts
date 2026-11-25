// The starter files come straight from the firmware folder, so the app and a freshly flashed box always agree.
import starterProject from '../../../firmware/CIRCUITPY/project.json';
import starterHooks from '../../../firmware/CIRCUITPY/my_box.py?raw';
import type { Project } from './types';

export function starter(): Project {
  return structuredClone(starterProject) as unknown as Project;
}

export const STARTER_MY_BOX: string = starterHooks;

/** Keys that reach Object.prototype instead of the project. A path with one of these is never a setting. */
export const isUnsafeKey = (key: string) => key === '__proto__' || key === 'prototype' || key === 'constructor';

/** Set a dotted path like "sounds.kick.decay_ms" on a copy of the project. Every parent must exist; the last key may
 *  be new (the starter file leaves optional fields like `drop` out, and the box fills them with defaults). */
export function setPath<T extends object>(obj: T, path: string, value: unknown): T {
  const copy = structuredClone(obj) as Record<string, unknown>;
  const parts = path.split('.');
  if (parts.some(isUnsafeKey)) throw new Error(`no such setting: ${path}`);
  let node: Record<string, unknown> | unknown[] = copy;
  for (const key of parts.slice(0, -1)) {
    const next = (node as Record<string, unknown>)[key];
    if (next === null || typeof next !== 'object') throw new Error(`no such setting: ${path}`);
    node = next as Record<string, unknown>;
  }
  const last = parts[parts.length - 1];
  (node as Record<string, unknown>)[last] = value;
  return copy as T;
}

import melodicSynth from '../../../firmware/examples/melodic_synth.py?raw';
import effectsBox from '../../../firmware/examples/effects_box.py?raw';
import pocketSynth from '../../../firmware/examples/pocket_synth.py?raw';
import midiController from '../../../firmware/examples/midi_controller.py?raw';
import rhythmGame from '../../../firmware/examples/rhythm_game.py?raw';
import addonMod from '../../../firmware/examples/addon_mod.py?raw';
import toolkitCode from '../../../firmware/examples/toolkit.py?raw';
import toolkitJson from '../../../firmware/examples/toolkit_project.json';
import melodicSynthJson from '../../../firmware/examples/melodic_synth_project.json';
import effectsBoxJson from '../../../firmware/examples/effects_box_project.json';
import pocketSynthJson from '../../../firmware/examples/pocket_synth_project.json';
import midiControllerJson from '../../../firmware/examples/midi_controller_project.json';
import rhythmGameJson from '../../../firmware/examples/rhythm_game_project.json';
import addonModJson from '../../../firmware/examples/addon_mod_project.json';
import { upgradeProject } from './upgrade';
import { briefOf } from './brief';
import { patternKey } from './pattern';

/** The my_box.py that goes with each starting point. The drum machine's is the one that ships on the box. */
export const STARTING_CODE: Record<string, string> = {
  beat_machine: STARTER_MY_BOX,
  melodic_synth: melodicSynth,
  effects_box: effectsBox,
  pocket_synth: pocketSynth,
  midi_controller: midiController,
  rhythm_game: rhythmGame,
  addon_mod: addonMod,
  toolkit: toolkitCode,
};

/** The project.json paired with each starting point. */
const STARTING_JSON: Record<string, unknown> = {
  beat_machine: starterProject,
  melodic_synth: melodicSynthJson,
  effects_box: effectsBoxJson,
  pocket_synth: pocketSynthJson,
  midi_controller: midiControllerJson,
  rhythm_game: rhythmGameJson,
  addon_mod: addonModJson,
  toolkit: toolkitJson,
};

/** A fresh copy of a starting point's project, or null for an unknown id. */
export function startingProject(id: unknown): Project | null {
  if (typeof id !== 'string' || !Object.hasOwn(STARTING_JSON, id)) return null;
  return upgradeProject(structuredClone(STARTING_JSON[id]) as Project);
}

/** The starting project a team's work is compared with: its own box's. An unknown box: the drum machine's. */
export function starterFor(project: Pick<Project, 'personality'>): Project {
  return startingProject(project.personality) ?? startingProject('beat_machine')!;
}

/** The my_box.py a team's code is compared with, picked the same way. */
export function starterCodeFor(project: Pick<Project, 'personality'>): string {
  const id: unknown = project.personality;
  return typeof id === 'string' && Object.hasOwn(STARTING_CODE, id) ? STARTING_CODE[id] : STARTER_MY_BOX;
}

/** The same JSON for equal values, whatever order their keys are in. */
function plain(value: unknown): string {
  return JSON.stringify(value, (_key, v: unknown) => (v !== null && typeof v === 'object' && !Array.isArray(v)
    ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => (a < b ? -1 : 1)))
    : v)) ?? '';
}

const WORK = ['sounds', 'pads', 'knobs', 'moves', 'hand', 'fx', 'screen', 'midi'] as const;

/** True when switching boxes would lose nothing the team made. The name, the card and the volume do not count. */
export function isUntouched(project: Project, code: string): boolean {
  const base = starterFor(project);
  if (project.personality !== base.personality || code !== starterCodeFor(project) || project.demo_lock === true) return false;
  const beat = ({ beat }: Project) => [beat.tempo, beat.swing, beat.chain ?? [],
    beat.patterns.map(patternKey).filter((key) => key !== patternKey({}))];
  return WORK.every((part) => plain(project[part]) === plain(base[part])) && plain(beat(project)) === plain(beat(base));
}

/** "Start from nothing": a plain scale on the pads, no beat, nothing mapped. A fresh copy each time. */
export function toolkitProject(): Project {
  return startingProject('toolkit')!;
}

export const REPLACE_QUESTION =
  'This replaces your project and code on this Chromebook. Export your project first to keep a copy. Continue?';

/** Switch to a starting point: the new project and code, or null when nothing should change. Picking the box the team
 *  already has keeps its work. It asks first only if the team made something: here (isUntouched), or on the box since
 *  the page last heard its beat (newOnBox). The card, the pitch lines and the team id stay, and so does a name the team
 *  typed. The brief counts the card as picked (mission 6). */
export function chooseStartingPoint(
  id: string,
  current: Project,
  code: string,
  ask: (question: string) => boolean,
  newOnBox = false,
): { project: Project; code: string } | null {
  if (id === current.personality && id !== 'toolkit') return null;      // "Start from nothing" is asked for again by name
  const fresh = startingProject(id);
  if (!fresh || ((newOnBox || !isUntouched(current, code)) && !ask(REPLACE_QUESTION))) return null;
  const named = Object.keys(STARTING_JSON).some((key) => startingProject(key)!.name === current.name) ? fresh.name : current.name;
  return {
    project: { ...fresh, name: named, brief: { ...briefOf(current), picked: true } },
    code: STARTING_CODE[id],
  };
}
