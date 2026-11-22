import { describe, expect, it } from 'vitest';
import { h } from 'preact';
import { BriefFields } from '../src/ui/BriefFields';
import { emptyBrief, type Brief } from '../src/project/brief';
import { elements, textIn } from './helpers';

const LABELS = ["Who it's for", 'One person in it', 'What they need', "Who it's for (pitch)", 'The problem', 'What it sounds like'];

/** label text -> the input inside that label */
function fields(brief: Brief, onBrief: (b: Brief) => void) {
  const out = new Map<string, Record<string, unknown>>();
  for (const el of elements(h(BriefFields, { brief, onBrief }))) {
    if (el.type !== 'label') continue;
    const input = elements(el.props.children).find((c) => c.type === 'input');
    const span = elements(el.props.children).find((c) => c.type === 'span');
    if (input && span) out.set(textIn(span), input.props);
  }
  return out;
}

describe('BriefFields', () => {
  it('has six labeled inputs, each capped at 80 characters', () => {
    const f = fields(emptyBrief(), () => {});
    expect([...f.keys()]).toEqual(LABELS);
    for (const props of f.values()) expect(props.maxLength).toBe(80);
  });

  it('typing in one field changes only that field', () => {
    let got: Brief | null = null;
    const brief = { ...emptyBrief(), community: 'my block' };
    const f = fields(brief, (b) => (got = b));
    (f.get('One person in it')!.onInput as (e: unknown) => void)({ currentTarget: { value: 'my cousin, 7' }, target: { value: 'my cousin, 7' } });
    expect(got).toEqual({ ...brief, person: 'my cousin, 7' });
    (f.get('The problem')!.onInput as (e: unknown) => void)({ currentTarget: { value: 'no music room' }, target: { value: 'no music room' } });
    expect(got!.pitch).toEqual({ who: '', problem: 'no music room', sound: '' });
  });

  it('says to describe the person, not name them', () => {
    expect(textIn(h(BriefFields, { brief: emptyBrief(), onBrief: () => {} }))).toContain('Describe them. No real names.');
  });

  it('the pitch who starts from the community only while it is empty', () => {
    const shown = (b: Brief) => fields(b, () => {}).get("Who it's for (pitch)")!.value;
    expect(shown({ ...emptyBrief(), community: 'my block' })).toBe('my block');
    expect(shown({ ...emptyBrief(), community: 'my block', pitch: { who: 'kids', problem: '', sound: '' } })).toBe('kids');
  });
});
