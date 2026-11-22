/// <reference types="vitest/config" />
import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { defineConfig, type Plugin } from 'vite';
import preact from '@preact/preset-vite';
import { buildId, stampSw } from './scripts/stampSw';

// Gives the offline cache in dist/sw.js a name that changes with every build (see scripts/stampSw.ts).
function stampServiceWorker(): Plugin {
  return {
    name: 'stamp-service-worker',
    apply: 'build',
    writeBundle(options, bundle) {
      const files: Record<string, string | Uint8Array> = {};
      for (const [name, out] of Object.entries(bundle)) files[name] = out.type === 'chunk' ? out.code : out.source;
      const path = join(options.dir ?? 'dist', 'sw.js');
      writeFileSync(path, stampSw(readFileSync(path, 'utf8'), buildId(files)));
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
