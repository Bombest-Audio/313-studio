// "Back to last working": the app keeps the last few versions of my_box.py that ran without an error.
export const MAX_VERSIONS = 10;

export interface Version {
  at: string;        // ISO time
  code: string;
}

/** Add a version that ran fine. Skips it if it matches the newest one, and keeps only the latest MAX_VERSIONS. */
export function remember(history: Version[], code: string, at: string): Version[] {
  if (history.length && history[history.length - 1].code === code) return history;
  return [...history, { at, code }].slice(-MAX_VERSIONS);
}

export function lastWorking(history: Version[]): Version | null {
  return history.length ? history[history.length - 1] : null;
}
