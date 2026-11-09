// Per-Chromebook autosave. localStorage can be missing or full (private window, policy), so every call is guarded.
// TODO(week 2): move to IndexedDB with run history ("Back to last working") and project export/import.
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
