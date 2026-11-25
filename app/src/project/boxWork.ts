// What the app works out about the box it is connected to: whose work it holds, whether its engine is old enough to
// need an update, and the one line to show about saving. Plain functions, so they are tested without a box.
import { briefOf, readBrief } from './brief';
import type { Project } from './types';

/** The engine this app needs for everything it shows (box.VERSION in firmware/CIRCUITPY/lib/box/__init__.py). */
export const ENGINE_NEEDED = '0.2.0';
export const OLD_ENGINE_NOTE = 'This box needs an update. Tell a helper.';
export const OTHER_TEAM_NOTE = "This box has another team's work. Press Save to box to put yours on it.";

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

/** True when the box holds work with a team id that is not this project's. */
export function isOtherTeams(project: Project, boxProject: unknown): boolean {
  const team = teamOn(boxProject);
  return team !== '' && team !== briefOf(project).team;
}

export interface SaveState {
  connected: boolean;
  simulated: boolean;     // the virtual box
  otherTeam: boolean;     // the box holds another team's work
  carried: boolean;       // work made on the virtual box has not reached a real one
  replaced: boolean;      // a pick or an import here has not reached the box
}

/** The one line about what Save to box will do, or null when there is nothing to say. */
export function saveNote(s: SaveState): { lead: string; next: string } | null {
  if (!s.connected) return null;
  if (s.otherTeam) {
    const [lead, next] = OTHER_TEAM_NOTE.split(/(?<=\.) /);
    return { lead, next };
  }
  if (s.carried && !s.simulated) return { lead: 'Your virtual box work is here.', next: 'Press Save to box to put it on this box.' };
  if (s.replaced) return { lead: 'Your new project is here.', next: 'Press Save to box to put it on your box.' };
  return null;
}
