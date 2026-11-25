// "Back to last working": the app keeps the last few versions of my_box.py that ran without an error, for each box.
export const MAX_VERSIONS = 10;

export interface Version {
  at: string;        // ISO time
  code: string;
  box?: string;      // the starting point it ran on (project.personality); versions from before that field are the drum machine's
}

const boxOf = (v: Version) => v.box ?? 'beat_machine';

/** Add a version that ran fine on `box`. Skips it if it matches that box's newest one, and keeps the latest
 *  MAX_VERSIONS of each box, so trying another box never pushes out the code of the first. */
export function remember(history: Version[], code: string, at: string, box: string): Version[] {
  if (lastWorking(history, box)?.code === code) return history;
  const ours = history.filter((v) => boxOf(v) === box);
  const dropped = new Set(ours.slice(0, Math.max(0, ours.length + 1 - MAX_VERSIONS)));
  return [...history.filter((v) => !dropped.has(v)), { at, code, box }];
}

/** Take out code that went wrong on `box` after it was remembered: an error can come long after the start. */
export function forget(history: Version[], code: string, box: string): Version[] {
  const kept = history.filter((v) => boxOf(v) !== box || v.code !== code);
  return kept.length === history.length ? history : kept;
}

/** The newest version that ran on `box`, or null. */
export function lastWorking(history: Version[], box: string): Version | null {
  return history.filter((v) => boxOf(v) === box).pop() ?? null;
}
