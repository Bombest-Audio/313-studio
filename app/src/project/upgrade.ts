// Older saved projects say moves.when is "shift". The box reads that as "live" (lib/box/project.py), so the app does too.
// Any project may hold a missing or damaged brief or personality (old files, hand edits); both come back as safe text.
import { readBrief } from './brief';
import type { Project } from './types';

/** A copy of a loaded project with old values replaced by today's, and a brief that is safe to show. */
export function upgradeProject(project: Project): Project {
  const when: unknown = project.moves?.when;
  const moves = when === 'shift' ? { ...project.moves, when: 'live' as const } : project.moves;
  const id: unknown = project.personality;
  return { ...project, personality: typeof id === 'string' ? id : 'beat_machine', moves, brief: readBrief(project.brief) };
}
