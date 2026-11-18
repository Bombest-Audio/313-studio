// Export and import of a whole team project as one file, so work can move between Chromebooks.
import type { AiLogEntry } from '../gemini/promptPack';
import type { Project } from './types';
import { upgradeProject } from './upgrade';

export const FILE_KIND = '313-studio-project';

export interface ProjectFile {
  kind: typeof FILE_KIND;
  version: 1;
  project: Project;
  code: string;
  aiLog: AiLogEntry[];
}

export type ImportResult = { ok: true; file: ProjectFile } | { ok: false; message: string };

export function exportProject(project: Project, code: string, aiLog: AiLogEntry[]): string {
  const file: ProjectFile = { kind: FILE_KIND, version: 1, project, code, aiLog };
  return JSON.stringify(file, null, 1);
}

function looksLikeProject(p: unknown): p is Project {
  if (!p || typeof p !== 'object') return false;
  const x = p as Partial<Project>;
  return (
    x.format === 1 &&
    typeof x.name === 'string' &&
    !!x.sounds && typeof x.sounds === 'object' &&
    Array.isArray(x.pads) && x.pads.length === 16 &&
    !!x.beat && Array.isArray(x.beat.patterns)
  );
}

export function importProject(text: string): ImportResult {
  let raw: Partial<ProjectFile>;
  try {
    raw = JSON.parse(text);
  } catch {
    return { ok: false, message: 'That file is not a 313 Studio project. It could not be read.' };
  }
  if (raw?.kind !== FILE_KIND) return { ok: false, message: 'That file is not a 313 Studio project.' };
  if (raw.version !== 1) return { ok: false, message: 'This project file is from a newer 313 Studio. Update the app first.' };
  if (!looksLikeProject(raw.project)) return { ok: false, message: 'The project inside that file is damaged.' };
  return {
    ok: true,
    file: {
      kind: FILE_KIND,
      version: 1,
      project: upgradeProject(raw.project),
      code: typeof raw.code === 'string' ? raw.code : '',
      aiLog: Array.isArray(raw.aiLog) ? raw.aiLog : [],
    },
  };
}

/** File name for a download: "Team Rhythm" -> "team-rhythm.313.json". */
export function fileNameFor(project: Project): string {
  const slug = project.name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'my-box';
  return `${slug}.313.json`;
}
