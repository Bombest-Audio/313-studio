import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { buildId, ID_TOKEN, LIST_TOKEN, precacheList, stampSw } from '../scripts/stampSw';

const SW = new TextDecoder().decode(readFileSync(new URL('../public/sw.js', import.meta.url)));
const count = (text: string, token: string) => text.split(token).length - 1;

describe('stamping the service worker', () => {
  it('has each token exactly once, in code, and never in a comment', () => {
    for (const token of [ID_TOKEN, LIST_TOKEN]) {
      expect(count(SW, token)).toBe(1);
      const line = SW.split('\n').find((l) => l.includes(token))!;
      expect(line.trimStart().startsWith('//')).toBe(false);
    }
  });
  it('replaces both tokens and touches nothing else', () => {
    const stamped = stampSw(SW, 'abc123', ['/', '/index.html']);
    expect(stamped).toContain("'313-studio-abc123'");
    expect(stamped).toContain('const PRECACHE = ["/","/index.html"];');
    expect(stamped).not.toContain(ID_TOKEN);
    expect(stamped).not.toContain(LIST_TOKEN);
    expect(stamped.replace('abc123', ID_TOKEN).replace('["/","/index.html"]', LIST_TOKEN)).toBe(SW);
  });
  it('fails the build if a token is missing or repeated, instead of shipping an unstamped worker', () => {
    expect(() => stampSw("const VERSION = 'x';", 'x', [])).toThrow(/exactly once/);
    expect(() => stampSw(SW + `\n// ${ID_TOKEN}`, 'x', [])).toThrow(/exactly once/);
    expect(() => stampSw(SW.replace(LIST_TOKEN, '[]'), 'x', [])).toThrow(/exactly once/);
  });
  it('lists every built file except the worker and source maps, with the app address first', () => {
    const urls = precacheList(['sw.js', 'index.html', 'assets/app-1.js', 'assets/app-1.js.map', 'icon.svg', 'manifest.webmanifest', 'assets/app-1.js']);
    expect(urls).toEqual(['./', './assets/app-1.js', './icon.svg', './index.html', './manifest.webmanifest']);
  });
  it('never precaches the board firmware for the flash page', () => {
    const urls = precacheList(['index.html', 'flash.html', 'firmware/index.json', 'firmware/x-full.uf2']);
    expect(urls).toEqual(['./', './flash.html', './index.html']);
  });
  it('gives a new cache name when any built file changes, a script or a file from public/', () => {
    const files = { 'index.html': '<html>', 'assets/app-1.js': 'a', 'icon.svg': '<svg>', 'manifest.webmanifest': '{}' };
    expect(buildId(files)).toBe(buildId({ ...files }));
    for (const name of Object.keys(files)) expect(buildId({ ...files, [name]: 'changed' }), name).not.toBe(buildId(files));
    expect(buildId({ ...files, 'extra.js': '' })).not.toBe(buildId(files));
  });
});

/** Runs a stamped worker against a fake cache and network, to follow an update and then the Wi-Fi going away. */
function worker(build: { id: string; files: Record<string, string> }, network: { up: boolean; serve: Record<string, string> }, stores: Map<string, Map<string, string>>, folder = '/') {
  const origin = 'https://studio.test';
  const handlers: Record<string, (event: unknown) => void> = {};
  const key = (u: string) => new URL(u, origin + folder).href;
  const fakeFetch = async (request: string | { url: string }) => {
    const url = key(typeof request === 'string' ? request : request.url);
    if (!network.up) throw new TypeError('Failed to fetch');
    const body = network.serve[new URL(url).pathname];
    if (body === undefined) return { ok: false, clone() { return this; }, text: async () => '' };
    return { ok: true, clone() { return this; }, text: async () => body };
  };
  const caches = {
    async open(name: string) {
      if (!stores.has(name)) stores.set(name, new Map());
      const store = stores.get(name)!;
      return {
        async addAll(urls: string[]) {
          for (const u of urls) {
            const res = await fakeFetch(u);
            if (!res.ok) throw new TypeError(`addAll: bad response for ${u}`);
            store.set(key(u), await res.text());
          }
        },
        async put(request: { url: string }, res: { text: () => Promise<string> }) { store.set(key(request.url), await res.text()); },
      };
    },
    async keys() { return [...stores.keys()]; },
    async delete(name: string) { return stores.delete(name); },
    async match(request: { url: string }) {
      for (const store of stores.values()) {
        const hit = store.get(key(request.url));
        if (hit !== undefined) return { ok: true, text: async () => hit };
      }
      return undefined;
    },
  };
  const self = {
    location: { origin, href: `${origin}${folder}sw.js` },
    addEventListener: (type: string, fn: (event: unknown) => void) => { handlers[type] = fn; },
    skipWaiting() {},
    clients: { claim() {} },
  };
  vm.runInNewContext(stampSw(SW, build.id, precacheList(Object.keys(build.files))), { self, caches, fetch: fakeFetch, URL, Promise, Response: { redirect: (to: string) => ({ text: async () => `to ${to}` }) } });

  const lifecycle = async (type: 'install' | 'activate') => {
    const pending: Promise<unknown>[] = [];
    handlers[type]({ waitUntil: (p: Promise<unknown>) => pending.push(p) });
    await Promise.all(pending);
  };
  const open = async (path: string) => {
    let answer: Promise<{ text: () => Promise<string> }> | undefined;
    handlers.fetch({ request: { url: origin + path, method: 'GET' }, respondWith: (p: Promise<{ text: () => Promise<string> }>) => { answer = p; } });
    try { return answer ? await (await answer).text() : null; } catch { return 'FAILED'; }
  };
  return { install: () => lifecycle('install'), activate: () => lifecycle('activate'), open };
}

describe('after an update, offline', () => {
  const v1 = { 'index.html': 'old app', 'assets/app-1.js': 'old js', 'icon.svg': 'icon' };
  const v2 = { 'index.html': 'new app', 'assets/app-2.js': 'new js', 'assets/style-2.css': 'new css', 'icon.svg': 'icon' };
  const asServed = (files: Record<string, string>): Record<string, string> => ({ ...Object.fromEntries(Object.entries(files).map(([k, v]) => ['/' + k, v])), '/': files['index.html'] });

  it('opens the new app with no Wi-Fi, including scripts that were never loaded', async () => {
    const stores = new Map<string, Map<string, string>>();
    const network = { up: true, serve: asServed(v1) };

    const old = worker({ id: 'one', files: v1 }, network, stores);
    await old.install();
    await old.activate();
    expect(await old.open('/')).toBe('old app');

    network.serve = asServed(v2);                              // the venue deploys an update; this Chromebook is online
    const fresh = worker({ id: 'two', files: v2 }, network, stores);
    await fresh.install();                                      // the page itself has not loaded app-2.js yet
    await fresh.activate();
    expect([...stores.keys()]).toEqual(['313-studio-two']);     // the old cache is gone, only the new one remains

    network.up = false;                                         // Wi-Fi goes away
    expect(await fresh.open('/')).toBe('new app');
    expect(await fresh.open('/index.html')).toBe('new app');
    expect(await fresh.open('/assets/app-2.js')).toBe('new js');
    expect(await fresh.open('/assets/style-2.css')).toBe('new css');
    expect(await fresh.open('/icon.svg')).toBe('icon');
  });

  it('under a path: opens with and without the last slash, and leaves the rest of the site alone', async () => {
    const stores = new Map([['beats-1', new Map<string, string>()], ['313-studio-old', new Map<string, string>()], ['313-pyodide-1', new Map<string, string>()]]);
    const network = { up: true, serve: Object.fromEntries(Object.entries(asServed(v1)).map(([k, v]) => ['/313-studio' + k, v])) };
    const ours = worker({ id: 'one', files: v1 }, network, stores, '/313-studio/');
    await ours.install();
    await ours.activate();
    expect([...stores.keys()]).toEqual(['beats-1', '313-pyodide-1', '313-studio-one']);     // another app's cache stays
    network.up = false;
    expect(await ours.open('/313-studio/')).toBe('old app');
    expect(await ours.open('/313-studio/assets/app-1.js')).toBe('old js');
    expect(await ours.open('/313-studio')).toBe('to https://studio.test/313-studio/');
    for (const other of ['/', '/beats/', '/313-studio-2/', '/313']) expect(await ours.open(other), other).toBeNull();
  });

  it('keeps the old app running if the update cannot be fully downloaded', async () => {
    const stores = new Map<string, Map<string, string>>();
    const network = { up: true, serve: asServed(v1) };
    const old = worker({ id: 'one', files: v1 }, network, stores);
    await old.install();
    await old.activate();

    network.serve = { ...asServed(v2) };
    delete network.serve['/assets/app-2.js'];                   // one file fails to download
    const fresh = worker({ id: 'two', files: v2 }, network, stores);
    await expect(fresh.install()).rejects.toThrow();            // the install fails, so the new worker never takes over
    network.up = false;
    expect(await old.open('/')).toBe('old app');
    expect(await old.open('/assets/app-1.js')).toBe('old js');
  });
});
