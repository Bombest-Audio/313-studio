import { describe, expect, it } from 'vitest';
import { h } from 'preact';
import { LogEntryForm } from '../src/ui/LogEntryForm';
import { elements, textIn } from './helpers';

const form = (request: string, kept: string, onAdd = () => {}) =>
  elements(h(LogEntryForm, { request, kept, onRequest: () => {}, onKept: () => {}, onAdd }));

describe('LogEntryForm', () => {
  it('has two labeled fields', () => {
    const labels = form('', '').filter((e) => e.type === 'label').map((e) => textIn(e));
    expect(labels.some((t) => t.startsWith('What did you ask?'))).toBe(true);
    expect(labels.some((t) => t.startsWith('What did you keep or change?'))).toBe(true);
  });

  it('adds only once something was asked', () => {
    const button = (els: ReturnType<typeof form>) => els.find((e) => e.type === 'button' && textIn(e) === 'Add to the AI log')!;
    expect(button(form('', 'Pulse')).props.disabled).toBe(true);
    let added = 0;
    const b = button(form('names?', '', () => added++));
    expect(b.props.disabled).toBe(false);
    (b.props.onClick as () => void)();
    expect(added).toBe(1);
  });
});
