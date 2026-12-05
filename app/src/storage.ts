// Per-Chromebook autosave. localStorage can be missing or full (private window, policy), so every call is guarded.
// Small settings live in localStorage. Bigger things (the run history, recorded clips) live in IndexedDB below.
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

// Settles when the transaction does, not the request: a full disk (QuotaExceededError) can abort a put after its
// request said yes.
function run<T>(mode: IDBTransactionMode, action: (table: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return openDb().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const done = (settle: () => void) => {
          db.close();
          settle();
        };
        try {
          const tx = db.transaction(TABLE, mode);
          const request = action(tx.objectStore(TABLE));
          tx.oncomplete = () => done(() => resolve(request.result));
          tx.onabort = () => done(() => reject(tx.error ?? request.error));
        } catch (e) {
          done(() => reject(e));
        }
      }),
  );
}

/** Like loadBig, but says whether IndexedDB answered. Code that must not overwrite unread data needs to know. */
export async function readBig(key: string): Promise<{ ok: true; value: unknown } | { ok: false }> {
  try {
    return { ok: true, value: await run('readonly', (t) => t.get(key)) };
  } catch {
    return { ok: false };
  }
}

/** Like storeBig, but says whether the value was kept. */
export async function writeBig(key: string, value: unknown): Promise<boolean> {
  try {
    await run('readwrite', (t) => t.put(value, key));
    return true;
  } catch {
    return false;
  }
}

/** Read and replace a value in one transaction. A rejected update leaves the current value in place. */
export async function updateBig(key: string, update: (current: unknown) => { value: unknown } | null): Promise<boolean> {
  try {
    let changed = false;
    await run('readwrite', (table) => {
      const request = table.get(key);
      request.onsuccess = () => {
        try {
          const next = update(request.result);
          if (next) {
            table.put(next.value, key);
            changed = true;
          }
        } catch {
          table.transaction.abort();
        }
      };
      return request;
    });
    return changed;
  } catch {
    return false;
  }
}

export async function loadBig<T>(key: string, fallback: T): Promise<T> {
  const read = await readBig(key);
  return read.ok && read.value !== undefined ? (read.value as T) : fallback;
}

export async function storeBig(key: string, value: unknown): Promise<void> {
  await writeBig(key, value);   /* not remembered: nothing else depends on it */
}

/** What Studio asks before it clears a Chromebook (the Start over button and the ?reset address). */
export const CLEAR_QUESTION =
  'Clear every mission and all work on this Chromebook? The project, code and AI log here are deleted. Work saved on the box stays there.';

/** Forget everything Studio keeps on this Chromebook: every setting here and the IndexedDB table (run history, clips).
 *  Missions come back as not done, because they are worked out from the project, code and AI log this clears. */
export async function clearAll(): Promise<void> {
  try {
    for (const key of Object.keys(localStorage)) if (key.startsWith(PREFIX)) localStorage.removeItem(key);
  } catch {
    /* storage unavailable: nothing was kept */
  }
  try {
    await run('readwrite', (table) => table.clear());
  } catch {
    /* no IndexedDB: nothing was kept there */
  }
}
