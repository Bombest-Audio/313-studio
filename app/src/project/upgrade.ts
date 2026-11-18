// Older saved projects say moves.when is "shift". The box reads that as "live" (lib/box/project.py), so the app does too.
import type { Project } from './types';

/** A copy of a loaded project with old values replaced by today's. A project that needs nothing comes back as it was. */
export function upgradeProject(project: Project): Project {
  const when: unknown = project.moves?.when;
  if (when === 'shift') return { ...project, moves: { ...project.moves, when: 'live' } };
  return project;
}
