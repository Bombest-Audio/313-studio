import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { buildId, PLACEHOLDER, stampSw } from '../scripts/stampSw';

describe('the offline cache name', () => {
  it('is stamped at build time, so a new build always gets a new cache', () => {
    const sw = new TextDecoder().decode(readFileSync(new URL('../public/sw.js', import.meta.url)));
    expect(sw).toContain(PLACEHOLDER);
    const stamped = stampSw(sw, 'abc123');
    expect(stamped).toContain("'313-studio-abc123'");
    expect(stamped).not.toContain(PLACEHOLDER);
  });
  it('changes when any built file changes, and not otherwise', () => {
    const files = { 'index.html': '<html>', 'assets/app-1.js': 'a' };
    expect(buildId(files)).toBe(buildId({ ...files }));
    expect(buildId(files)).not.toBe(buildId({ ...files, 'assets/app-1.js': 'b' }));
    expect(buildId(files)).not.toBe(buildId({ ...files, 'extra.js': '' }));
  });
  it('fails the build if the placeholder is missing, instead of shipping an unstamped worker', () => {
    expect(() => stampSw("const VERSION = '313-studio-v0.1.0';", 'x')).toThrow(/__BUILD_ID__/);
  });
});
