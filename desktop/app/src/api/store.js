// The one store of what the services said. The shared worker fills it; screens read slices through hooks.
import { useSyncExternalStore } from "react";

const emptyConn = () => ({ up: null, since: null });

function initial() {
  return {
    conn: { exec: emptyConn(), fleet: emptyConn(), composer: emptyConn(), door2: emptyConn() },
    mission: null,
    log: [],
    plans: [],
    fleet: null,
    robots: null,
    runs: null,
    results: {},
    windows: 1,
    leader: true,
    world: { objects: {}, robots: {}, sightings: {}, zones: {}, session: null },
  };
}

let slices = initial();
const listeners = new Set();

function notify() {
  for (const fn of [...listeners]) fn(slices);
}

export const getStore = () => slices;

export function setSlices(patch) {
  let changed = false;
  const next = { ...slices };
  for (const [name, value] of Object.entries(patch)) {
    if (!Object.hasOwn(slices, name)) throw new Error(`The store has no slice "${name}".`);
    if (!Object.is(slices[name], value)) {
      next[name] = value;
      changed = true;
    }
  }
  if (!changed) return;
  slices = next;
  notify();
}

export function resetStore() {
  slices = initial();
  notify();
}

export function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function useSlice(name) {
  if (!Object.hasOwn(slices, name)) throw new Error(`The store has no slice "${name}".`);
  return useSyncExternalStore(
    (fn) => subscribe(fn),
    () => slices[name],
    () => slices[name],
  );
}
