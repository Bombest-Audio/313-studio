// Start over (Box panel) and ?reset clear what this Chromebook keeps, and only Studio's own keys.
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CLEAR_QUESTION, clearAll, load, store } from '../src/storage';

function fakeLocalStorage() {
  const data = new Map<string, string>();
  return {
    getItem: (k: string) => data.get(k) ?? null,
    setItem: (k: string, v: string) => void data.set(k, v),
    removeItem: (k: string) => void data.delete(k),
    get length() { return data.size; },
    key: (i: number) => [...data.keys()][i] ?? null,
    clear: () => data.clear(),
    _keys: () => [...data.keys()],
  };
}

describe('clearAll', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('forgets missions, project, code and AI log, and leaves other sites’ keys alone', async () => {
    const ls = fakeLocalStorage();
    vi.stubGlobal('localStorage', new Proxy(ls, { ownKeys: () => ls._keys(), getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }) }));
    for (const key of ['missions_earned', 'project', 'my_box', 'ailog']) store(key, [1]);
    ls.setItem('other-app:thing', '1');
    await clearAll();
    for (const key of ['missions_earned', 'project', 'my_box', 'ailog']) expect(load(key, 'gone')).toBe('gone');
    expect(ls.getItem('other-app:thing')).toBe('1');
  });

  it('carries on with no storage at all', async () => {
    vi.stubGlobal('localStorage', undefined);
    vi.stubGlobal('indexedDB', undefined);
    await expect(clearAll()).resolves.toBeUndefined();
  });

  it('asks in plain words', () => {
    for (const sentence of CLEAR_QUESTION.split(/[.?]\s*/).filter(Boolean)) expect(sentence.split(/\s+/).length).toBeLessThan(25);
    expect(CLEAR_QUESTION).not.toMatch(/[–—]/);
  });
});
