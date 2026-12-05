// Puts the pretend box into the app: the box's own Python files (read straight from ../firmware, never copied into app/)
// as one JSON file, and Pyodide, the Python that runs them in the page. Both are served from our own address, so the
// pretend box works with no Wi-Fi once a Chromebook has loaded them.
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

export const BOX_WORKER = 'pretend/box-worker.js';
export const BOX_FILES = 'pretend/box-files.json';
export const PYODIDE_FILES = ['pyodide.js', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json'];

/** The folder in the build that holds Pyodide. The version is in it, so a new Pyodide is a new address. */
export const pyodideFolder = (version: string) => `pyodide/${version}`;

function walk(root: string, base: string, keep: (path: string) => boolean): string[] {
  return readdirSync(join(root, base), { withFileTypes: true }).flatMap((entry) => {
    const path = `${base}/${entry.name}`;
    if (entry.isDirectory()) return entry.name === '__pycache__' ? [] : walk(root, path, keep);
    return keep(path) ? [path] : [];
  });
}

/** btoa takes one character per byte, in pieces short enough to spread. */
function base64(bytes: Uint8Array): string {
  let text = '';
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(text);
}

/** Path -> base64 for every file the pretend box needs, from the firmware folder. */
export function boxFiles(firmware: string): Record<string, string> {
  // The kit's wave tables are WAV files the engine opens by name from kit.json. Without them every kit drum is a blip.
  const keep = (path: string) => /\.(py|json|bin)$/.test(path) || /^CIRCUITPY\/sounds\/kit\/[^/]+\.wav$/.test(path);
  const names = [...walk(firmware, 'sim', keep), ...walk(firmware, 'CIRCUITPY', keep)];
  return Object.fromEntries(names.sort().map((name) => [name, base64(readFileSync(join(firmware, name)))]));
}
