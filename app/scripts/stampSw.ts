// The offline cache name in public/sw.js has to change whenever the app does, or a Chromebook that opened an earlier
// build keeps serving the old files from its cache. Nobody should have to remember to bump it, so the build stamps it
// with a hash of everything it emitted.
import { createHash } from 'node:crypto';

export const PLACEHOLDER = '__BUILD_ID__';

/** A short id from the names and contents of the built files: new app, new id. */
export function buildId(files: Record<string, string | Uint8Array>): string {
  const hash = createHash('sha256');
  for (const name of Object.keys(files).sort()) hash.update(name).update('\0').update(files[name]).update('\0');
  return hash.digest('hex').slice(0, 12);
}

/** Put the id into the service worker source. Throws if the placeholder is gone, so a build never ships an unstamped one. */
export function stampSw(source: string, id: string): string {
  if (!source.includes(PLACEHOLDER)) throw new Error(`sw.js has no ${PLACEHOLDER} to stamp`);
  return source.replaceAll(PLACEHOLDER, id);
}
