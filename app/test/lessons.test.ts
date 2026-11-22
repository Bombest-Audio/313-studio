// The lessons in app/public/lessons are plain pages with no build step, so nothing else checks them. These tests keep
// the list of lessons, the files and the writing rules (CLAUDE.md) in step.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const read = (name: string) => new TextDecoder().decode(readFileSync(new URL(`../public/lessons/${name}`, import.meta.url)));
const kit = read('lesson.js');
const pages = [...kit.matchAll(/\['([a-z-]+\.html)', '([^']+)'\]/g)].map((m) => m[1]);

describe('lessons', () => {
  it('lists the nine pages', () => {
    expect(pages).toEqual(['index.html', 'path.html', 'pops.html', 'memory.html', 'shorter-cleanup.html', 'timing.html', 'four-ways.html',
      'detective.html', 'make-it-yours.html']);
  });

  it.each(pages)('%s exists, has a title, the shared look and the nav', (name) => {
    const page = read(name);
    expect(page).toMatch(/<title>[^<]+<\/title>/);
    expect(page).toContain('<link rel="stylesheet" href="lesson.css">');
    expect(page).toContain('<script src="lesson.js"></script>');
    expect(page).toContain('id="topnav"');
    expect(page).toContain('id="pager"');
  });

  it.each([...pages, 'lesson.js', 'lesson.css'])('%s follows the writing rules', (name) => {
    const text = read(name).replace(/https?:\/\/[^\s"']+/g, '');   // web addresses are not words a student reads
    expect(text).not.toMatch(/[–—]/);                       // no en or em dashes
    expect(text).not.toMatch(/&[mn]dash;|\\u201[34]/);                    // nor spelled another way
    expect(text).not.toMatch(/Bombest|Raspberry|Adafruit|Waveshare|Anthropic|Google|OpenAI|Gemini|Claude|ChatGPT/i);   // no company or product names
  });

  it.each(pages)('%s: the script loads and its model runs without a page', (name) => {
    // Each page keeps its model apart from its page code, which is skipped when there is no document.
    const scripts = [...read(name).matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
    expect(scripts.length).toBe(1);
    expect(() => new Function(scripts[0])()).not.toThrow();
  });

  it('applies the firmware cleanup margin to whole milliseconds', () => {
    const model = read('shorter-cleanup.html').match(/<script>([\s\S]*?)<\/script>/)![1];
    const { fits, verdictFor } = new Function(model + '\nreturn { fits, verdictFor };')();
    expect(fits(19.9, 23.2)).toBe(true);
    expect(fits(20, 23.2)).toBe(false);
    expect(fits(24.1, 23.2)).toBe(false);
    expect(verdictFor(null, 23.2)).toContain('did not try');
    expect(verdictFor(23.2, 23.2)).toContain('at least as long');
  });

  it('only links to lessons that exist', () => {
    for (const name of pages) {
      for (const [, target] of read(name).matchAll(/href="([a-z-]+\.html)"/g)) expect(pages).toContain(target);
    }
  });

  it('opens the lesson index from the page menu without replacing the studio tab', () => {
    const shell = readFileSync(new URL('../src/app.tsx', import.meta.url), 'utf8');
    const menu = shell.match(/<nav class="nav"[^>]*>([\s\S]*?)<\/nav>/)?.[1];
    const link = menu?.match(/<a\b[^>]*href="\/lessons\/index\.html"[^>]*>/)?.[0];
    expect(link).toContain('target="_blank"');
    expect(link).toMatch(/\brel="[^"]*\bnoopener\b/);
    expect(pages).toContain('index.html');
  });

  it('every idea on the menu starts from an ask the helper can take', () => {
    const asks = [...read('make-it-yours.html').matchAll(/\['[A-Za-z ]+', [123], '[^']+', '(?:[^'\\]|\\.)+', '((?:[^'\\]|\\.)+)'\]/g)].map((m) => m[1]);
    expect(asks.length).toBe(20);
    for (const ask of asks) expect(ask.length).toBeLessThanOrEqual(1000);   // the helper refuses longer asks (LIMITS.request)
  });
});
