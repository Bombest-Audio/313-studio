// When the box refuses a change, the page must show what the box really holds, or a Save to box would write
// the refused value to project.json anyway. The box is the truth: copy its value for that path into our project.
import { STEPS, type Project } from './types';
import { patternKey } from './pattern';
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
  if (path.split('.')[0] === 'brief') return project;        // app data: the box only carries it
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
  if (section === undefined) return project;
  if (top === 'sounds') return { ...project, sounds: { ...project.sounds, ...structuredClone(section as Project['sounds']) } };   // sounds made here stay
  return { ...project, [top]: structuredClone(section) };
}

/** The sound a change is about, if the change needs the box to know that sound. */
function soundOf(path: string, value: unknown): string | null {
  const parts = path.split('.');
  if (parts[0] === 'sounds') return parts[1] ?? null;
  if (parts[0] === 'pads') return typeof value === 'string' ? value : null;
  if (parts[0] === 'beat' && parts[1] === 'patterns') return parts[3] ?? null;
  return null;
}

/** A sound made in the app reaches the box with Save to box. Until then the box would refuse every change about it,
 *  so those changes wait here. boxSounds is what the box said it has, or null when it has not said. */
export function waitsForSave(path: string, value: unknown, boxSounds: readonly string[] | null): boolean {
  const sound = soundOf(path, value);
  return sound !== null && boxSounds !== null && !boxSounds.includes(sound);
}

/** After the box's beat replaced ours: put back the rows of sounds the box does not have yet. */
export function keepNewRows(ours: Project, saved: Project, boxSounds: readonly string[] | null): Project {
  if (boxSounds === null) return saved;
  const patterns = saved.beat.patterns.map((pattern, i) => {
    const rows = Object.entries(ours.beat.patterns[i] ?? {}).filter(([sound]) => !boxSounds.includes(sound) && Object.hasOwn(ours.sounds, sound));
    return rows.length ? { ...pattern, ...Object.fromEntries(rows) } : pattern;
  });
  return { ...saved, beat: { ...saved.beat, patterns } };
}

/** The project Save to box writes. Its beat comes from the box, because STEP edits on the box are newer than the
 *  page's copy, unless the app just replaced the whole project (start from nothing, an imported file): then the box
 *  still holds the old project, and its beat must not come back. */
export function withBoxBeat(project: Project, boxProject: unknown, appReplacedProject: boolean): Project {
  if (appReplacedProject) return project;
  const beat = boxProject !== null && typeof boxProject === 'object' ? (boxProject as { beat?: unknown }).beat : undefined;
  const taken = readBeat(beat);
  return taken ? { ...project, beat: structuredClone(taken) } : project;
}

/** A beat from a box or from storage, or null when it is not one. */
export function readBeat(beat: unknown): Project['beat'] | null {
  if (!beat || typeof beat !== 'object' || Array.isArray(beat)) return null;
  const candidate = beat as Partial<Project['beat']>;
  if (!Number.isFinite(candidate.tempo) || !Array.isArray(candidate.patterns) || !candidate.patterns.length ||
      !candidate.patterns.every((pattern) => pattern && typeof pattern === 'object' && !Array.isArray(pattern) &&
        Object.values(pattern).every((row) => typeof row === 'string'))) return null;
  return beat as Project['beat'];
}

/** The beat without the pattern that happens to be picked: what a team would miss. */
const beatWork = (beat: Project['beat']) => JSON.stringify([beat.tempo, beat.swing, beat.chain ?? [], beat.patterns.map(patternKey)]);

/** Who changed the beat since the last save from here (`base`) when a box that holds our work is plugged in. A box
 *  forgets what was not saved when it loses power, so the box is not always the newer one.
 *  'same': nothing to do. 'box': the page takes the box's beat. 'page': the box gets the page's. 'both': the page keeps
 *  its own until Save to box. */
export function newerBeat(project: Project, boxProject: unknown, base: Project['beat'], boxSounds: readonly string[] | null): 'same' | 'box' | 'page' | 'both' {
  const taken = takeBoxBeat(project, boxProject, boxSounds);
  if (!taken || beatWork(taken.beat) === beatWork(project.beat)) return 'same';
  const rows = base.patterns.map((pattern) =>
    Object.fromEntries(Object.entries(pattern).filter(([sound]) => Object.hasOwn(project.sounds, sound))));
  const was = { ...project, beat: { ...base, patterns: rows } };
  if (beatWork(was.beat) === beatWork(project.beat)) return 'box';
  const box = takeBoxBeat(was, boxProject, boxSounds);
  return box && beatWork(box.beat) === beatWork(was.beat) ? 'page' : 'both';
}

/** The changes that make the box's beat the page's, as [path, value], or null when only a save can: a box can't drop a
 *  pattern, and a new one may hold only sounds it does not have yet. */
export function beatChanges(project: Project, boxProject: unknown): [string, unknown][] | null {
  const box = withBoxBeat(project, boxProject, false).beat;
  const ours = project.beat;
  if (box === ours || box.patterns.length !== ours.patterns.length) return null;
  const changes: [string, unknown][] = [];
  for (const key of ['tempo', 'swing'] as const) if (box[key] !== ours[key]) changes.push([`beat.${key}`, ours[key]]);
  ours.patterns.forEach((pattern, i) => {
    for (const sound of Object.keys(project.sounds)) {
      const row = pattern[sound] ?? '.'.repeat(STEPS);
      if (patternKey({ [sound]: row }) !== patternKey({ [sound]: box.patterns[i][sound] ?? '' })) changes.push([`beat.patterns.${i}.${sound}`, row]);
    }
  });
  if (JSON.stringify(box.chain ?? []) !== JSON.stringify(ours.chain ?? [])) changes.push(['beat.chain', ours.chain ?? []]);
  return changes;
}

const beatKey = (beat: Project['beat']) => JSON.stringify([beat.tempo, beat.swing, beat.current, beat.chain ?? [], beat.patterns.map(patternKey)]);

/** The project with the box's beat, for a box that holds our work (boxWork 'ours'). Rows of sounds this project does not
 *  have are left out, and rows of sounds the box does not have yet stay. The same object when the beat is the same.
 *  Null when the box sent no beat. */
export function takeBoxBeat(project: Project, boxProject: unknown, boxSounds: readonly string[] | null): Project | null {
  const taken = withBoxBeat(project, boxProject, false);
  if (taken === project) return null;
  const patterns = taken.beat.patterns.map((pattern) =>
    Object.fromEntries(Object.entries(pattern).filter(([sound]) => Object.hasOwn(project.sounds, sound))));
  const next = keepNewRows(project, { ...taken, beat: { ...taken.beat, patterns } }, boxSounds);
  return beatKey(next.beat) === beatKey(project.beat) ? project : next;
}
