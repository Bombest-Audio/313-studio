// The offline cache in public/sw.js has to change whenever the app does, and it has to hold the whole app, or a
// Chromebook that updated while online opens the new index.html offline and finds none of the new scripts. Nobody
// should have to remember either, so the build fills in two things in dist/sw.js: a cache name that is a hash of every
// built file (the emitted assets and the files copied from public/), and the list of those files to precache.
import { createHash } from 'node:crypto';
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

// The two tokens the build replaces. Each appears exactly once in public/sw.js, in code. Its comments never spell
// them, so stamping cannot rewrite a comment and a test can count them.
export const ID_TOKEN = '__BUILD_ID__';
export const LIST_TOKEN = '__PRECACHE__';

/** A short id from the names and contents of the built files: any change to any file gives a new id. */
export function buildId(files: Record<string, string | Uint8Array>): string {
  const hash = createHash('sha256');
  for (const name of Object.keys(files).sort()) hash.update(name).update('\0').update(files[name]).update('\0');
  return hash.digest('hex').slice(0, 12);
}

/** The URLs to precache, relative to the worker: the app's address and every built file except the worker itself, source maps, Pyodide, which
 *  is big and has its own cache (src/sim/pyodideFiles.ts), and the board firmware for the flash page (firmware/), which no team needs. */
export function precacheList(names: string[]): string[] {
  const urls = names
    .filter((n) => n !== 'sw.js' && !n.endsWith('.map') && !n.startsWith('pyodide/') && !n.startsWith('firmware/'))
    .map((n) => `./${n}`);
  return ['./', ...[...new Set(urls)].sort()];
}

/** Put the id and the file list into the service worker source. Throws if either token is missing or repeated. */
export function stampSw(source: string, id: string, urls: string[]): string {
  for (const token of [ID_TOKEN, LIST_TOKEN]) {
    const count = source.split(token).length - 1;
    if (count !== 1) throw new Error(`sw.js must have ${token} exactly once, it has ${count}`);
  }
  return source.replace(ID_TOKEN, id).replace(LIST_TOKEN, JSON.stringify(urls));
}

/** Every file under a built folder, by path relative to it with forward slashes, except the worker. */
export function readBuild(dir: string, base = ''): Record<string, Uint8Array> {
  const files: Record<string, Uint8Array> = {};
  for (const entry of readdirSync(join(dir, base), { withFileTypes: true })) {
    const rel = base ? `${base}/${entry.name}` : entry.name;
    if (entry.isDirectory()) Object.assign(files, readBuild(dir, rel));
    else if (rel !== 'sw.js') files[rel] = readFileSync(join(dir, rel));
  }
  return files;
}
