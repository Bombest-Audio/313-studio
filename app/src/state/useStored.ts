// State that is kept on this Chromebook: it starts from what was stored and is stored again on every change.
import { useEffect, useRef, useState } from 'preact/hooks';
import { load, loadBig, store, storeBig } from '../storage';

type SetState<T> = (value: T | ((before: T) => T)) => void;

/** Like useState, kept in localStorage under `key`. fix() repairs a stored value from an older version of the app. */
export function useStored<T>(key: string, fallback: () => T, fix: (stored: T) => T = (stored) => stored): [T, SetState<T>] {
  const [value, setValue] = useState<T>(() => fix(load(key, fallback())));
  useEffect(() => store(key, value), [value]);
  return [value, setValue];
}

/**
 * Like useState, kept in IndexedDB under `key`, for things too big for localStorage. Reading it takes a moment, so
 * the state starts as `empty`. Nothing is written until the stored value has been read, so it is never wiped.
 */
export function useStoredBig<T extends unknown[]>(key: string, empty: T): [T, SetState<T>] {
  const [value, setValue] = useState<T>(empty);
  const loaded = useRef(false);
  useEffect(() => {
    loadBig<T>(key, empty).then((saved) => {
      loaded.current = true;
      setValue((now) => (now.length ? now : saved));
    });
  }, []);
  useEffect(() => {
    if (loaded.current) storeBig(key, value);
  }, [value]);
  return [value, setValue];
}
