// When the box refuses a change, the page must show what the box really holds, or a Save to box would write
// the refused value to project.json anyway. The box is the truth: copy its value for that path into our project.
import type { Project } from './types';
import { isUnsafeKey, setPath } from './starter';

function valueAt(root: unknown, path: string): unknown {
  let node = root;
  for (const key of path.split('.')) {
    if (node === null || typeof node !== 'object' || isUnsafeKey(key) || !Object.hasOwn(node, key)) return undefined;
    node = (node as Record<string, unknown>)[key];
  }
  return node;
}

/** A copy of `project` where `path` holds what the box holds. If the box has nothing at that path (it may have
 *  fewer patterns, say), the whole top-level section is copied from the box instead. */
export function adoptFromBox(project: Project, path: string, boxProject: unknown): Project {
  if (boxProject === null || typeof boxProject !== 'object' || path.split('.').some(isUnsafeKey)) return project;
  const boxValue = valueAt(boxProject, path);
  if (boxValue !== undefined) {
    try {
      return setPath(project, path, structuredClone(boxValue));
    } catch {
      // a parent is missing here: fall through and take the whole section
    }
  }
  const top = path.split('.')[0];
  const section = Object.hasOwn(boxProject, top) ? (boxProject as Record<string, unknown>)[top] : undefined;
  return section === undefined ? project : { ...project, [top]: structuredClone(section) };
}

/** The project Save to box writes. Its beat comes from the box, because STEP edits on the box are newer than the
 *  page's copy, unless the app just replaced the whole project (start from nothing, an imported file): then the box
 *  still holds the old project, and its beat must not come back. */
export function withBoxBeat(project: Project, boxProject: unknown, appReplacedProject: boolean): Project {
  if (appReplacedProject) return project;
  const beat = boxProject !== null && typeof boxProject === 'object' ? (boxProject as { beat?: unknown }).beat : undefined;
  if (!beat || typeof beat !== 'object' || Array.isArray(beat)) return project;
  const candidate = beat as Partial<Project['beat']>;
  if (!Number.isFinite(candidate.tempo) || !Array.isArray(candidate.patterns) || !candidate.patterns.length ||
      !candidate.patterns.every((pattern) => pattern && typeof pattern === 'object' && !Array.isArray(pattern) &&
        Object.values(pattern).every((row) => typeof row === 'string'))) return project;
  return { ...project, beat: structuredClone(beat) as Project['beat'] };
}
