// The flash page (src/flash) must ship with both board images, and they must be the release its index describes.
// They live in firmware/flash-images (written by firmware/cpfork/full_uf2.py, kept in Git), not in public/, so this
// plugin is the only way they reach the site: the build checks every image against the index and then writes it to
// dist/firmware/. A missing index, a missing image or a wrong byte stops the build. The dev server serves the same files.
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Plugin } from 'vite';
import { BOARD_FOR, imagePages, parseIndex, type FirmwareEntry, type Model } from '../src/flash/firmware';

export interface CheckedImage {
  entry: FirmwareEntry;
  bytes: Uint8Array;
}

/** Check the index and every image it lists. `read` returns a file's bytes, or undefined when the file is missing. */
export function checkFlashImages(read: (name: string) => Uint8Array | undefined): CheckedImage[] {
  const raw = read('index.json');
  if (!raw) throw new Error('firmware/flash-images/index.json is missing. Run firmware/cpfork/full_uf2.py into that folder.');
  let index: unknown;
  try {
    index = JSON.parse(new TextDecoder().decode(raw));
  } catch (error) {
    throw new Error(`firmware/flash-images/index.json is not JSON: ${String(error)}`);
  }
  const models = Object.fromEntries(Object.entries(BOARD_FOR).map(([model, board]) => [board, model as Model]));
  return parseIndex(index).map((entry) => {
    const bytes = read(entry.file);
    if (!bytes) throw new Error(`The ${entry.board} image ${entry.file} is missing from firmware/flash-images.`);
    if (bytes.length !== entry.bytes) throw new Error(`${entry.file} is ${bytes.length} bytes, the index says ${entry.bytes}.`);
    const sha = createHash('sha256').update(bytes).digest('hex');
    if (sha !== entry.sha256) throw new Error(`${entry.file} has sha256 ${sha}, the index says ${entry.sha256}.`);
    try {
      imagePages(bytes, models[entry.board]);
    } catch (error) {
      throw new Error(`${entry.file} is not a whole firmware + drive image: ${error instanceof Error ? error.message : String(error)}`);
    }
    return { entry, bytes };
  });
}

/** Read a file from a folder, or undefined if it is not there. */
export function folderReader(dir: string): (name: string) => Uint8Array | undefined {
  return (name) => {
    if (name.includes('/') || name.includes('\\') || name.startsWith('.')) return undefined;
    try {
      return readFileSync(join(dir, name));
    } catch {
      return undefined;
    }
  };
}

/** Check the images at the start of every build and write them to firmware/ in the output; serve them in dev. */
export function flashImages(dir: string): Plugin {
  let images: CheckedImage[] = [];
  return {
    name: 'flash-images',
    buildStart() {
      try {
        images = checkFlashImages(folderReader(dir));
      } catch (error) {
        this.error(`Flash page images: ${error instanceof Error ? error.message : String(error)}`);
      }
    },
    generateBundle() {
      for (const { entry, bytes } of images) this.emitFile({ type: 'asset', fileName: `firmware/${entry.file}`, source: bytes });
    },
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const path = (req.url ?? '').split('?')[0];
        if (!path.startsWith('/firmware/')) return next();
        const bytes = images.find(({ entry }) => path === `/firmware/${entry.file}`)?.bytes;
        if (!bytes) return next();
        res.setHeader('Content-Type', 'application/octet-stream');
        res.end(bytes);
      });
    },
  };
}
