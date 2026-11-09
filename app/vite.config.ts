/// <reference types="vitest/config" />
import { defineConfig } from 'vite';
import preact from '@preact/preset-vite';

// The app imports the box's starter files (../firmware/CIRCUITPY) and the student API page (../docs/box-api.md)
// directly, so there is one source of truth for each. fs.allow lets the dev server read outside app/.
export default defineConfig({
  plugins: [preact()],
  server: { fs: { allow: ['..'] } },
  build: {
    rollupOptions: { output: { manualChunks: { editor: ['codemirror', '@codemirror/lang-python', '@codemirror/state'] } } },
  },
  test: { environment: 'node', include: ['test/**/*.test.ts'] },
});
