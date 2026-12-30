// What the app works out about the box it is connected to: whose work it holds, whether its engine is old enough to
// need an update, and the one line to show about saving. Plain functions, so they are tested without a box.
import { briefOf, isTeamId, readBrief } from './brief';
import type { Project } from './types';

/** The engine this app needs for everything it shows (box.VERSION in firmware/CIRCUITPY/lib/box/__init__.py). */
export const ENGINE_NEEDED = '0.7.13';
export const OLD_ENGINE_NOTE = 'This box needs an update. Tell a helper.';
export const OTHER_TEAM_NOTE = "This box has another team's work. Press Save to box to put yours on it.";
export const COPY_NOTE = 'This box has a different copy of your work. Press Save to box to put this one on it.';
export const NONE_NOTE = 'This box does not have your work yet. Press Save to box to put it on.';

/** True when the box names an engine older than ENGINE_NEEDED. A version that can't be read is not called old. */
export function engineIsOld(version: unknown): boolean {
  const numbers = typeof version === 'string' ? version.match(/^(\d+)\.(\d+)(?:\.(\d+))?/) : null;
  if (!numbers) return false;
  const needed = ENGINE_NEEDED.split('.').map(Number);
  for (let i = 0; i < needed.length; i++) {
    const have = Number(numbers[i + 1] ?? 0);
    if (have !== needed[i]) return have < needed[i];
  }
  return false;
}

/** The team id in a project the box sent, or '' for a fresh box, an older one, or no answer. */
export function teamOn(boxProject: unknown): string {
  return boxProject !== null && typeof boxProject === 'object' ? readBrief((boxProject as { brief?: unknown }).brief).team : '';
}

/** The id of the save a box holds, or '' when it has none. */
export function saveOn(boxProject: unknown): string {
  const brief = boxProject !== null && typeof boxProject === 'object' ? (boxProject as { brief?: unknown }).brief : null;
  const save = brief !== null && typeof brief === 'object' ? (brief as { save?: unknown }).save : '';
  return isTeamId(save) ? save : '';
}

/** The project.json a save writes to a real box: the project with the id of this save beside the team id. The app's
 *  own copy never holds it (readBrief drops it). */
export function withSave(project: Project, save: string): object {
  return { ...project, brief: { ...briefOf(project), save } };
}

/** The saves a box may hold and still be the one this Chromebook saved to, newest first: tries that broke off, because
 *  project.json may have been written before they did, and last in the list the save that reached a box. */
const MAX_SAVES = 3;
export function readSaves(stored: unknown): string[] {
  return Array.isArray(stored) ? stored.filter(isTeamId).slice(0, MAX_SAVES) : [];
}

/** The list with a new try. The last one in it always stays: the box may still hold it. */
export function withTry(saves: readonly string[], save: string): string[] {
  return saves.length < MAX_SAVES ? [save, ...saves] : [save, ...saves.slice(0, MAX_SAVES - 2), saves[saves.length - 1]];
}

/** What a box holds, seen from this Chromebook. Only an 'ours' box gives its beat to the page and to Save to box, and
 *  only an 'ours' box hears changes as they are made. */
export type BoxWork =
  | 'unknown'   // it has not said yet
  | 'ours'      // the last save from here, or a box and a Chromebook that were never saved to
  | 'copy'      // our team's work, but not the last save from here: older, or from another Chromebook
  | 'none'      // no team's work: a spare, a new flash or a lost project.json
  | 'other';    // another team's work

const isObject = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);

/** True when this is a whole project, as a box sends it. Anything less says nothing about whose work the box holds. */
export function isBoxProject(v: unknown): boolean {
  return isObject(v) && isObject(v.sounds) && Array.isArray(v.pads) && isObject(v.beat) && Array.isArray(v.beat.patterns);
}

/** saves is readSaves. The virtual box (simulated) started from this page's project, so it needs no save id. A box that
 *  sent nothing usable has not said. */
export function boxWork(project: Project, boxProject: unknown, saves: readonly string[], simulated: boolean): BoxWork {
  if (!isBoxProject(boxProject)) return 'unknown';
  const team = teamOn(boxProject);
  if (team !== '' && team !== briefOf(project).team) return 'other';
  const sameBox = ((boxProject as { personality?: unknown }).personality ?? project.personality) === project.personality;
  const known = simulated || (saves.length ? saves.includes(saveOn(boxProject)) : team === '');
  if (known && sameBox) return 'ours';
  return team === '' ? 'none' : 'copy';
}

/** Words for a box that is not ours: what it holds, and what Save to box does about it. */
const NOTES: Record<Exclude<BoxWork, 'ours' | 'unknown'>, string> = { other: OTHER_TEAM_NOTE, copy: COPY_NOTE, none: NONE_NOTE };
export const SILENT_NOTE = 'the box did not say whose work it has. Press Save to box again to put yours on it.';

/** True when Save to box must say what the box holds before it writes over it. `shown` is what the page says already,
 *  `replaced` is a pick, an import or virtual box work that the page says Save to box will write, and `silent` is true
 *  when this box was asked once before and did not answer. */
export function mustAsk(work: BoxWork, shown: BoxWork, replaced: boolean, silent: boolean): boolean {
  if (work === 'ours') return false;
  if (work === 'unknown') return !silent;
  if (work === shown) return false;
  return work === 'other' || !replaced;
}

/** The same, for a box that said so only when Save to box asked: nothing was written yet. */
export function pressAgain(work: Exclude<BoxWork, 'ours'>): string {
  if (work === 'unknown') return SILENT_NOTE;
  const note = NOTES[work].replace('Press Save to box', 'Press Save to box again');
  return note[0].toLowerCase() + note.slice(1);
}

const twoParts = (note: string) => {
  const [lead, next] = note.split(/(?<=\.) /);
  return { lead, next };
};

export interface SaveState {
  connected: boolean;
  simulated: boolean;     // the virtual box
  holds: BoxWork;         // what the connected box holds
  carried: boolean;       // work made on the virtual box has not reached a real one
  replaced: boolean;      // a pick or an import here has not reached the box
}

/** The one line about what Save to box will do, or null when there is nothing to say. */
export function saveNote(s: SaveState): { lead: string; next: string } | null {
  if (!s.connected) return null;
  if (s.holds === 'other') return twoParts(NOTES.other);
  if (s.carried && !s.simulated) return { lead: 'Your virtual box work is here.', next: 'Press Save to box to put it on this box.' };
  if (s.replaced) return { lead: 'Your newest work is here.', next: 'Press Save to box to put it on your box.' };
  return s.holds === 'ours' || s.holds === 'unknown' ? null : twoParts(NOTES[s.holds]);
}
