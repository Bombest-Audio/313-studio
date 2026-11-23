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

import pocketSynth from '../../../firmware/examples/pocket_synth.py?raw';
import midiController from '../../../firmware/examples/midi_controller.py?raw';
import rhythmGame from '../../../firmware/examples/rhythm_game.py?raw';
import addonMod from '../../../firmware/examples/addon_mod.py?raw';
import toolkitCode from '../../../firmware/examples/toolkit.py?raw';
import toolkitJson from '../../../firmware/examples/toolkit_project.json';
import pocketSynthJson from '../../../firmware/examples/pocket_synth_project.json';
import midiControllerJson from '../../../firmware/examples/midi_controller_project.json';
import rhythmGameJson from '../../../firmware/examples/rhythm_game_project.json';
import addonModJson from '../../../firmware/examples/addon_mod_project.json';
import { upgradeProject } from './upgrade';
import { briefOf } from './brief';

/** The my_box.py that goes with each starting point. The beat machine's is the one that ships on the box. */
export const STARTING_CODE: Record<string, string> = {
  beat_machine: STARTER_MY_BOX,
  pocket_synth: pocketSynth,
  midi_controller: midiController,
  rhythm_game: rhythmGame,
  addon_mod: addonMod,
  toolkit: toolkitCode,
};

/** The project.json that goes with each starting point, from firmware/examples/. The beat machine has none: it is the
 *  starter project, and picking it changes nothing on the box. */
const STARTING_JSON: Record<string, unknown> = {
  pocket_synth: pocketSynthJson,
  midi_controller: midiControllerJson,
  rhythm_game: rhythmGameJson,
  addon_mod: addonModJson,
  toolkit: toolkitJson,
};

/** Does picking this starting point load a project of its own (and so replace the team's)? */
export const hasStartingProject = (id: string) => Object.hasOwn(STARTING_JSON, id);

/** A fresh copy of a starting point's project, or null for the beat machine and unknown ids. */
export function startingProject(id: string): Project | null {
  if (!hasStartingProject(id)) return null;
  return upgradeProject(structuredClone(STARTING_JSON[id]) as Project);
}

/** "Start from nothing": a plain scale on the pads, no beat, nothing mapped. A fresh copy each time. */
export function toolkitProject(): Project {
  return startingProject('toolkit')!;
}

export const REPLACE_QUESTION =
  'This replaces your project and code on this Chromebook. Export your project first to keep a copy. Continue?';

/** Switch to a starting point that has its own project: the new project and code, or null if there is none or the
 *  team says no. The team's name and brief stay, and the brief counts the card as picked (mission 6). */
export function chooseStartingPoint(
  id: string,
  current: Project,
  ask: (question: string) => boolean,
): { project: Project; code: string } | null {
  const fresh = startingProject(id);
  if (!fresh || !ask(REPLACE_QUESTION)) return null;
  return {
    project: { ...fresh, name: current.name, brief: { ...briefOf(current), picked: true } },
    code: STARTING_CODE[id],
  };
}
