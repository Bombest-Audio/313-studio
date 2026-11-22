import { describe, expect, it } from 'vitest';
import { acceptedCount, exportAiLog, outsideEntry, readAiLog } from '../src/ai/aiLog';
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

  it('an outside entry with a number for kept still exports', () => {
    const odd = { at: '2026-12-05T14:00:00Z', kind: 'outside', request: 'names?', accepted: true, added: 0, removed: 0, kept: 7 } as unknown as AiLogEntry;
    expect(exportAiLog('Team', [odd])).toContain('Kept: 7');
  });

  it('an imported log keeps only entries that look like entries', () => {
    const good = outsideEntry('names?', 'Pulse');
    const log = readAiLog([null, 5, 'x', { kind: 'code' }, good, { at: 'now', kind: 'code', request: 'hi', accepted: 'yes', added: 2, removed: 0 }]);
    expect(log).toHaveLength(2);
    expect(log[0]).toEqual(good);
    expect(log[1]).toMatchObject({ kind: 'code', request: 'hi', accepted: false, added: 2, removed: 0 });
    expect(readAiLog('nope')).toEqual([]);
    expect(() => acceptedCount(log)).not.toThrow();
  });

  it('a malformed outside entry cannot break the project import or count as an answer', () => {
    const [entry] = readAiLog([{ ...outsideEntry('names?', 'Pulse'), kept: { toString: null, valueOf: null } }]);
    expect(entry).toMatchObject({ accepted: false, kept: '' });
    expect(exportAiLog('Team', [entry])).toContain('Kept nothing.');
  });

  it('an entry from another app version still exports a readable line', () => {
    const odd = { at: 'not a date', kind: 'mystery', request: 42, accepted: true, added: 1, removed: 0 } as unknown as AiLogEntry;
    const text = exportAiLog('Team', [odd]);
    expect(text).toContain('Asked an AI');
    expect(text).toContain('Asked: 42');
  });
});
