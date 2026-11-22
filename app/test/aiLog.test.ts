import { describe, expect, it } from 'vitest';
import { acceptedCount, exportAiLog, outsideEntry } from '../src/ai/aiLog';
import type { AiLogEntry } from '../src/ai/promptPack';

describe('AI log entries for outside AI', () => {
  it("an outside entry exports what was asked and kept, and counts as used", () => {
    const e = outsideEntry('names?', 'Pulse', new Date('2026-12-05T14:00:00'));
    expect(e).toMatchObject({ kind: 'outside', request: 'names?', kept: 'Pulse', accepted: true, added: 0, removed: 0 });
    const text = exportAiLog('Team', [e]);
    expect(text).toContain("Asked their team's AI chat");
    expect(text).toContain('Asked: names?');
    expect(text).toContain('Kept: Pulse');
    expect(acceptedCount([e])).toBe(1);
  });

  it('keeping nothing says so and does not count as used', () => {
    const e = outsideEntry('a slogan?', '  ');
    expect(e.accepted).toBe(false);
    expect(exportAiLog('Team', [e])).toContain('Kept nothing.');
  });

  it('cuts long text to 1,000 characters', () => {
    const e = outsideEntry('x'.repeat(5000), 'y'.repeat(5000));
    expect(e.request).toHaveLength(1000);
    expect(e.kept).toHaveLength(1000);
  });

  it('an entry from another app version still exports a readable line', () => {
    const odd = { at: 'not a date', kind: 'mystery', request: 42, accepted: true, added: 1, removed: 0 } as unknown as AiLogEntry;
    const text = exportAiLog('Team', [odd]);
    expect(text).toContain('Asked an AI');
    expect(text).toContain('Asked: 42');
  });
});
