// Export and import of a whole team project as one file, so work can move between Chromebooks.
import type { AiLogEntry } from '../ai/promptPack';
import { toBoxRate } from '../audio/wav';
import { readAiLog } from '../ai/aiLog';
import type { Project } from './types';
import { shownName } from './boxes';
import { upgradeProject } from './upgrade';

export const FILE_KIND = '313-studio-project';

export type Clips = Record<string, Uint8Array>;

export interface ProjectFile {
  kind: typeof FILE_KIND;
  version: 1;
  project: Project;
  code: string;
  aiLog: AiLogEntry[];
  /** Recorded clips as base64 WAV, by name without ".wav". Files saved before clips were packed lack this. */
  clips?: Record<string, string>;
}

export type ImportResult =
  | { ok: true; file: ProjectFile; clips: Clips }
  | { ok: false; message: string };

const MAX_CLIP_BYTES = 200_000;          // the app makes at most 3 s at 22,050 Hz mono 16-bit, about 132 KB
export const CLIP_NAME = /^[A-Za-z0-9_-]{1,40}$/;

export function toBase64(bytes: Uint8Array): string {
  let text = '';
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(text);
}

export function fromBase64(text: string): Uint8Array {
  const raw = atob(text);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

/** The clip a sound plays, as a name without ".wav", or null if it plays none. */
export function clipNameOf(sound: { wave?: unknown; clip?: unknown }): string | null {
  if (sound.wave !== 'clip' || typeof sound.clip !== 'string') return null;
  return sound.clip.replace(/\.wav$/i, '');
}

/** Names of recorded clips whose audio this app does not hold. */
export function missingClips(project: Project, clips: Clips): string[] {
  const names = Object.values(project.sounds).map(clipNameOf).filter((n): n is string => n !== null);
  return [...new Set(names)].filter((n) => !Object.hasOwn(clips, n));
}

export function exportProject(project: Project, code: string, aiLog: AiLogEntry[], clips: Clips = {}): string {
  const packed: Record<string, string> = {};
  const used = new Set(Object.values(project.sounds).map(clipNameOf));
  for (const [name, wav] of Object.entries(clips)) if (used.has(name)) packed[name] = toBase64(wav);
  const file: ProjectFile = { kind: FILE_KIND, version: 1, project, code, aiLog, clips: packed };
  return JSON.stringify(file, null, 1);
}

const isObject = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const isNum = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const isMapping = (v: unknown) => isObject(v) && typeof v.target === 'string' && isNum(v.min) && isNum(v.max);

/** True when the whole project has the shape the box reads. A file that fails would be saved to the box as it is. */
function looksLikeProject(p: unknown): p is Project {
  if (!isObject(p)) return false;
  if (p.format !== 1 || typeof p.name !== 'string' || !isNum(p.volume)) return false;
  if (!isObject(p.sounds) || !Object.values(p.sounds).every(isObject)) return false;
  if (!Array.isArray(p.pads) || p.pads.length !== 16) return false;
  if (!p.pads.every((n) => n === null || typeof n === 'string')) return false;
  const b = p.beat;
  if (!isObject(b) || !isNum(b.tempo) || !isNum(b.swing) || !Number.isInteger(b.current)) return false;
  if (!Array.isArray(b.chain) || !b.chain.every((n) => Number.isInteger(n))) return false;
  if (!Array.isArray(b.patterns) || b.patterns.length === 0) return false;
  if (!b.patterns.every((pt) => isObject(pt) && Object.values(pt).every((v) => typeof v === 'string'))) return false;
  if (!isObject(p.knobs) || !Object.values(p.knobs).every(isMapping)) return false;
  if (!isObject(p.moves) || !isMapping(p.moves.tilt_x) || !isMapping(p.moves.tilt_y)) return false;
  if (!isObject(p.hand) || !isMapping(p.hand.distance)) return false;
  return isObject(p.fx) && isObject(p.fx.echo) && isObject(p.screen) && isObject(p.midi);
}

/** Decode the clips in a file. Anything that is not a small WAV with a safe name is left out. A clip from before
 *  22,050 Hz is converted, so the box can play it. */
function readClips(packed: unknown): Clips {
  const out: Clips = Object.create(null);
  if (!isObject(packed)) return out;
  for (const [name, text] of Object.entries(packed)) {
    if (!CLIP_NAME.test(name) || typeof text !== 'string') continue;
    try {
      const packedWav = fromBase64(text);
      const riff = String.fromCharCode(...packedWav.subarray(0, 4));
      if (packedWav.length <= 44 || packedWav.length > MAX_CLIP_BYTES || riff !== 'RIFF') continue;
      const wav = toBoxRate(packedWav);
      if (wav.length <= MAX_CLIP_BYTES) out[name] = wav;
    } catch {
      /* not base64: leave this clip out */
    }
  }
  return out;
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
      aiLog: readAiLog(raw.aiLog),
    },
    clips: readClips(raw.clips),
  };
}

/** File name for a download: "Team Rhythm" -> "team-rhythm.313.json". */
export function fileNameFor(project: Project): string {
  const slug = shownName(project).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'my-box';
  return `${slug}.313.json`;
}
