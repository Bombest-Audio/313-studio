// What the page and the pretend box's worker say to each other.

/** The pretend box's disk when it starts: "/project.json", "/my_box.py", "/sounds/clap.wav". */
export type BoxDisk = Record<string, Uint8Array>;

export interface RuntimeAssets {
  firmware: Record<string, string>;
  pyodide: Record<string, ArrayBuffer>;
}

export type ToWorker =
  | { start: { files: BoxDisk } }
  | { write: string };

export type FromWorker =
  | { loaded: true }             // the page has handed the worker its runtime files: Python starts now
  | { ready: true }
  | { alive: true }              // sent about twice a second while the box runs: silence means team code is stuck
  | { data: string }             // text from the box, as a serial port would give it
  | { failed: string };
