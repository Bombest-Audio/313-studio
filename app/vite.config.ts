/// <reference types="vitest/config" />
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { defineConfig, type Plugin } from 'vite';
import preact from '@preact/preset-vite';
import { buildId, precacheList, readBuild, stampSw } from './scripts/stampSw';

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

// The app imports the box's starter files (../firmware/CIRCUITPY) and the student API page (../docs/box-api.md)
// directly, so there is one source of truth for each. fs.allow lets the dev server read outside app/.
export default defineConfig({
  plugins: [preact(), stampServiceWorker()],
  server: { fs: { allow: ['..'] } },
  build: {
    rollupOptions: { output: { manualChunks: { editor: ['codemirror', '@codemirror/lang-python', '@codemirror/state'] } } },
  },
  test: { environment: 'node', include: ['test/**/*.test.ts'] },
});
