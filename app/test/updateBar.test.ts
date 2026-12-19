// An open tab learns about a new deploy and reloads itself when idle, never during a box save or run.
import { describe, expect, it, vi } from 'vitest';
import { holdReload, noteInput, readyToReload, showUpdateBar, UPDATE_TEXT, watchForUpdates } from '../src/updateBar';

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
  it('shows once, says what happens, and reloads at once on a click', () => {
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

  it('waits for a pause and for the box to finish, then reloads by itself', () => {
    vi.useFakeTimers();
    const doc = fakeDocument() as any;
    doc.visibilityState = 'visible';
    const target = new EventTarget();
    const workers = Object.assign(target, { controller: {} }) as unknown as ServiceWorkerContainer;
    const reload = vi.fn();
    noteInput(Date.now());                 // typing right now
    holdReload(true);                      // and a box save in flight
    watchForUpdates(workers, doc as unknown as Document, undefined, reload);
    target.dispatchEvent(new Event('controllerchange'));
    expect(doc.getElementById('update-bar')).toBeTruthy();
    vi.advanceTimersByTime(10_000);
    expect(reload).not.toHaveBeenCalled(); // still saving
    holdReload(false);
    vi.advanceTimersByTime(5000);
    expect(reload).toHaveBeenCalledOnce(); // saved, and quiet for 3 s
    vi.useRealTimers();
  });

  it('reloads at once when the page is idle or hidden, and not on the first install', () => {
    expect(readyToReload(Date.now() + 10_000, false)).toBe(true);
    noteInput(Date.now());
    expect(readyToReload(Date.now(), false)).toBe(false);
    expect(readyToReload(Date.now(), true)).toBe(true);
    for (const hadOne of [true, false]) {
      const doc = fakeDocument() as any;
      doc.visibilityState = 'hidden';
      const target = new EventTarget();
      const workers = Object.assign(target, { controller: hadOne ? {} : null }) as unknown as ServiceWorkerContainer;
      const reload = vi.fn();
      watchForUpdates(workers, doc as unknown as Document, undefined, reload);
      target.dispatchEvent(new Event('controllerchange'));
      expect(reload).toHaveBeenCalledTimes(hadOne ? 1 : 0);
    }
  });
});
