// An open tab learns about a new deploy and offers a reload, but never reloads by itself.
import { describe, expect, it, vi } from 'vitest';
import { showUpdateBar, UPDATE_TEXT, watchForUpdates } from '../src/updateBar';

/** Just enough of a document for the bar: elements with text, style, attributes, children and click handlers. */
function fakeDocument() {
  const all: Record<string, any>[] = [];
  const make = (tag: string) => {
    const el: Record<string, any> = {
      tag, id: '', style: {}, children: [] as any[], textContent: '', type: '', attrs: {} as Record<string, string>, clicks: [] as (() => void)[],
      setAttribute(k: string, v: string) { el.attrs[k] = v; },
      append(...kids: any[]) { el.children.push(...kids); all.push(...kids); },
      addEventListener(_: string, f: () => void) { el.clicks.push(f); },
    };
    return el;
  };
  const body = make('body');
  const doc = {
    body,
    createElement: make,
    getElementById: (id: string) => all.find((el) => el.id === id) ?? null,
    count: (id: string) => all.filter((el) => el.id === id).length,
  };
  return doc;
}

describe('the update bar', () => {
  it('shows once, says what to do, and reloads only on a click', () => {
    const doc = fakeDocument();
    const reload = vi.fn();
    const bar = showUpdateBar(doc as unknown as Document, reload) as any;
    expect(showUpdateBar(doc as unknown as Document, reload)).toBe(bar);
    expect(doc.count('update-bar')).toBe(1);
    expect(bar.attrs.role).toBe('status');
    const [words, button] = bar.children;
    expect(words.textContent).toBe(UPDATE_TEXT);
    expect(reload).not.toHaveBeenCalled();
    button.clicks.forEach((f: () => void) => f());
    expect(reload).toHaveBeenCalledOnce();
    for (const sentence of UPDATE_TEXT.split(/(?<=\.)\s+/)) expect(sentence.split(/\s+/).length).toBeLessThan(25);
    expect(UPDATE_TEXT).not.toMatch(/[–—]/);
  });

  it('shows when a new app takes over a page that already had one, not on the first install', () => {
    for (const hadOne of [true, false]) {
      const doc = fakeDocument();
      const target = new EventTarget();
      const workers = Object.assign(target, { controller: hadOne ? {} : null }) as unknown as ServiceWorkerContainer;
      watchForUpdates(workers, doc as unknown as Document);
      target.dispatchEvent(new Event('controllerchange'));
      expect(!!doc.getElementById('update-bar')).toBe(hadOne);
    }
  });
});
