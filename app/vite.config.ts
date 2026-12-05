/// <reference types="vitest/config" />
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, transformWithEsbuild, type Plugin } from 'vite';
import preact from '@preact/preset-vite';
import { buildId, precacheList, readBuild, stampSw } from './scripts/stampSw';
import { BOX_FILES, BOX_WORKER, boxFiles, PYODIDE_FILES, pyodideFolder } from './scripts/pretendBox';
import { flashImages } from './scripts/flashImages';

// Fills in the cache name and the precache list in dist/sw.js (see scripts/stampSw.ts). It reads the finished output
// folder, not just the emitted bundle, so files copied from public/ are in the hash and the list too.
function stampServiceWorker(): Plugin {
  return {
    name: 'stamp-service-worker',
    apply: 'build',
    writeBundle(options) {
      const dir = options.dir ?? 'dist';
      const files = readBuild(dir);
      const path = join(dir, 'sw.js');
      writeFileSync(path, stampSw(readFileSync(path, 'utf8'), buildId(files), precacheList(Object.keys(files))));
    },
  };
}

const PYODIDE = fileURLToPath(new URL('./node_modules/pyodide/', import.meta.url));
const WORKER_SOURCE = fileURLToPath(new URL('./src/sim/boxWorker.ts', import.meta.url));
const FIRMWARE = fileURLToPath(new URL('../firmware', import.meta.url));
const FLASH_IMAGES = join(FIRMWARE, 'flash-images');      // the flash page's board images (scripts/flashImages.ts)
const PYODIDE_VERSION = (JSON.parse(readFileSync(join(PYODIDE, 'package.json'), 'utf8')) as { version: string }).version;
const TYPES: Record<string, string> = { mjs: 'text/javascript', js: 'text/javascript', wasm: 'application/wasm', json: 'application/json' };

// The pretend box's files (scripts/pretendBox.ts): written into the build, and served from where they are in dev.
function pretendBox(): Plugin {
  const folder = pyodideFolder(PYODIDE_VERSION);
  const worker = async () => (await transformWithEsbuild(readFileSync(WORKER_SOURCE, 'utf8'), WORKER_SOURCE, {
    format: 'iife', target: 'es2022', minify: true, sourcemap: false,
  })).code;
  return {
    name: 'pretend-box',
    async generateBundle() {
      this.emitFile({ type: 'asset', fileName: BOX_WORKER, source: await worker() });
      for (const name of PYODIDE_FILES) this.emitFile({ type: 'asset', fileName: `${folder}/${name}`, source: readFileSync(join(PYODIDE, name)) });
      this.emitFile({ type: 'asset', fileName: BOX_FILES, source: JSON.stringify(boxFiles(FIRMWARE)) });
    },
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const path = (req.url ?? '').split('?')[0];
        const name = PYODIDE_FILES.find((f) => path === `/${folder}/${f}`);
        if (!name && path !== `/${BOX_FILES}` && path !== `/${BOX_WORKER}`) return next();
        res.setHeader('Content-Type', TYPES[path.split('.').pop()!] ?? 'application/octet-stream');
        try {
          if (name) res.end(readFileSync(join(PYODIDE, name)));
          else if (path === `/${BOX_FILES}`) res.end(JSON.stringify(boxFiles(FIRMWARE)));
          else res.end(await worker());
        } catch (error) {
          next(error);
        }
      });
    },
  };
}

// The app imports the box's starter files (../firmware/CIRCUITPY) and the student API page (../docs/box-api.md)
// directly, so there is one source of truth for each. fs.allow lets the dev server read outside app/.
export default defineConfig({
  base: './',       // every address is relative: the same build works at the top of a site and under /313-studio/
  plugins: [preact(), pretendBox(), flashImages(FLASH_IMAGES), stampServiceWorker()],
  define: { __PYODIDE_VERSION__: JSON.stringify(PYODIDE_VERSION) },
  server: { fs: { allow: ['..'] } },
  build: {
    rollupOptions: {
      // flash.html: the "Flash a box" page for the person preparing boards (src/flash). Not linked from the app.
      input: { main: fileURLToPath(new URL('./index.html', import.meta.url)), flash: fileURLToPath(new URL('./flash.html', import.meta.url)) },
      output: { manualChunks: { editor: ['codemirror', '@codemirror/lang-python', '@codemirror/state'] } },
    },
  },
  test: { environment: 'node', include: ['test/**/*.test.ts'] },
});
