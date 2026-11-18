// When the box refuses a change, the page must show what the box really holds, or a Save to box would write
// the refused value to project.json anyway. The box is the truth: copy its value for that path into our project.
import type { Project } from './types';
import { setPath } from './starter';

function valueAt(root: unknown, path: string): unknown {
  let node = root;
  for (const key of path.split('.')) {
    if (node === null || typeof node !== 'object') return undefined;
    node = (node as Record<string, unknown>)[key];
  }
  return node;
}

/** A copy of `project` where `path` holds what the box holds. If the box has nothing at that path (it may have
 *  fewer patterns, say), the whole top-level section is copied from the box instead. */
export function adoptFromBox(project: Project, path: string, boxProject: unknown): Project {
  if (boxProject === null || typeof boxProject !== 'object') return project;
  const boxValue = valueAt(boxProject, path);
  if (boxValue !== undefined) {
    try {
      return setPath(project, path, structuredClone(boxValue));
    } catch {
      // a parent is missing here: fall through and take the whole section
    }
  }
  const top = path.split('.')[0];
  const section = (boxProject as Record<string, unknown>)[top];
  return section === undefined ? project : { ...project, [top]: structuredClone(section) };
}
