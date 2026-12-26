// The operator's name: asked once per browser window session. It is a label on approvals and re-arms, not a login.
import { useSyncExternalStore } from "react";

const KEY = "hive:name";
const MAX = 60;
const listeners = new Set();
const waiting = [];
let asking = false;
let memory = null;

const area = () => (typeof sessionStorage === "undefined" ? null : sessionStorage);

export function getName() {
  const s = area();
  if (!s) return memory;
  try {
    return s.getItem(KEY);
  } catch {
    return memory;
  }
}

function notify() {
  listeners.forEach((fn) => fn());
}

export function setName(name) {
  const clean = String(name ?? "").trim();
  if (clean.length < 1 || clean.length > MAX) throw new RangeError(`A name has 1 to ${MAX} characters.`);
  memory = clean;
  try {
    area()?.setItem(KEY, clean);
  } catch {
    /* storage is blocked: the name lasts until the page is closed */
  }
  asking = false;
  waiting.splice(0).forEach((resolve) => resolve(clean));
  notify();
}

export function requireName() {
  const name = getName();
  if (name) return Promise.resolve(name);
  return new Promise((resolve) => {
    waiting.push(resolve);
    asking = true;
    notify();
  });
}

function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export const useName = () => useSyncExternalStore(subscribe, getName, () => null);
export const useNameAsked = () => useSyncExternalStore(subscribe, () => asking || getName() === null, () => true);
