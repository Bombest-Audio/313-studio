// "Copy the box API for any AI chat" (Code page): everything an AI chat needs, before the team asks anything.
import { describe, expect, it } from 'vitest';
import { API_PACK_ASK, buildApiPack } from '../src/ai/promptPack';
import { projectFacts } from '../src/ai/packText';
import { starter, STARTER_MY_BOX } from '../src/project/starter';

describe('the box API pack', () => {
  const text = buildApiPack({ code: STARTER_MY_BOX, facts: projectFacts(starter(), null) });

  it('holds the rules, the team code and the whole API, and ends by asking the chat to wait', () => {
    expect(text).toContain('Reply with ONE complete my_box.py');
    expect(text).toContain(STARTER_MY_BOX.trim().split('\n')[0]);
    for (const name of ['@box.on_pad', '@box.on_step', 'box.music.scale', 'box.sounds.make', 'box.beat.tempo']) expect(text).toContain(name);
    expect(text.trim().endsWith(API_PACK_ASK)).toBe(true);
  });

  it('has no request of its own and follows the writing rules', () => {
    expect(text).toContain('(they will ask in their next message)');
    expect(text).not.toMatch(/[–—]/);
    expect(text).not.toMatch(/Anthropic|Claude|Gemini|OpenAI|Google/);
  });
});
