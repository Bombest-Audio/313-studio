// The three boxes teams pick from, and the other starting points. Ids are project.personality; `sign` is the letter on
// the table sign and the box card.
import type { Project } from './types';

export interface StartingPoint {
  id: string;
  title: string;
  text: string;
  sign?: string;
}

export const BOXES: readonly StartingPoint[] = [
  { id: 'beat_machine', title: 'Drum machine', sign: 'D', text: 'A drum on every pad. Build a beat and play over it.' },
  { id: 'melodic_synth', title: 'Melodic synth', sign: 'S', text: 'Sixteen notes that sound good together. Play melodies and chords.' },
  { id: 'effects_box', title: 'Effects processor', sign: 'E', text: 'Play a sound, then crunch it or send it into space.' },
];

/** Shown closed, under the three boxes. */
export const MORE_POINTS: readonly StartingPoint[] = [
  { id: 'pocket_synth', title: 'Pocket synth', text: 'Play a scale with the pads and bend notes with tilt.' },
  { id: 'midi_controller', title: 'MIDI controller', text: 'Play other instruments from the box.' },
  { id: 'rhythm_game', title: 'Rhythm game', text: 'Hit the pad the screen shows before the bar ends.' },
  { id: 'addon_mod', title: 'Add-on mods', text: 'The screen says which sensor is plugged in. The library opens at 3:30.' },
];

export const STARTING_POINTS: readonly StartingPoint[] = [...BOXES, ...MORE_POINTS];

/** The words for a project's box, or null for one the app does not know. */
export function boxTitle(personality: string): string | null {
  return STARTING_POINTS.find((p) => p.id === personality)?.title ?? null;
}

const DRUM_STARTER_NAME = 'Starter beat machine';

/** The name at the top of the app. The drum starter's file keeps its old name, so it is shown as its card title. */
export function shownName(project: Project): string {
  return project.name === DRUM_STARTER_NAME ? 'Drum machine' : project.name;
}

/** Which box it is, to show beside a name the team chose. Null when the name already says it. */
export function shownBox(project: Project): string | null {
  const title = boxTitle(project.personality);
  return title === shownName(project) ? null : title;
}
