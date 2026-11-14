// Per-Chromebook autosave. localStorage can be missing or full (private window, policy), so every call is guarded.
// Small settings live in localStorage. Bigger things (the run history) live in IndexedDB below.
const PREFIX = '313studio:';

export function load<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(PREFIX + key);
    return raw === null ? fallback : (JSON.parse(raw) as T);
  } catch {
    return fallback;
  }
}

export function store(key: string, value: unknown) {
  try {
    localStorage.setItem(PREFIX + key, JSON.stringify(value));
  } catch {
    /* storage unavailable: the box copy is still the backup */
  }
}

// IndexedDB: a single table of key -> value. Missing or blocked IndexedDB just means nothing is remembered.
const DB_NAME = '313studio';
const TABLE = 'kv';

function openDb(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') return reject(new Error('no IndexedDB'));
    const request = indexedDB.open(DB_NAME, 1);
    request.onupgradeneeded = () => request.result.createObjectStore(TABLE);
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

function run<T>(mode: IDBTransactionMode, action: (table: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return openDb().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const request = action(db.transaction(TABLE, mode).objectStore(TABLE));
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      }),
  );
}

export async function loadBig<T>(key: string, fallback: T): Promise<T> {
  try {
    const value = await run('readonly', (t) => t.get(key));
    return value === undefined ? fallback : (value as T);
  } catch {
    return fallback;
  }
}

export async function storeBig(key: string, value: unknown): Promise<void> {
  try {
    await run('readwrite', (t) => t.put(value, key));
  } catch {
    /* not remembered: nothing else depends on it */
  }
}
