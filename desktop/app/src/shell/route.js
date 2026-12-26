// The address keeps the tab: "#/fleet/rover-01". A reload or a link lands on the same view.
import { useMemo, useSyncExternalStore } from "react";

export const TABS = [
  ["mission", "Mission"],
  ["fleet", "Fleet"],
  ["map", "Map"],
  ["composer", "Composer"],
];

/* The Models page has no tab: it opens from the gear. */
const KNOWN = new Set([...TABS.map(([id]) => id), "models"]);

function decode(part) {
  try {
    return decodeURIComponent(part);
  } catch {
    return part;
  }
}

export function parseRoute(hash) {
  const text = String(hash ?? "");
  if (!text.startsWith("#/")) return { tab: "mission", parts: [] };
  const [tab, ...parts] = text.slice(2).split("/").filter(Boolean).map(decode);
  return KNOWN.has(tab) ? { tab, parts } : { tab: "mission", parts: [] };
}

export const href = (tab, ...parts) => `#/${[tab, ...parts].map((part) => encodeURIComponent(part)).join("/")}`;

export function go(tab, ...parts) {
  window.location.hash = href(tab, ...parts);
}

function subscribe(fn) {
  window.addEventListener("hashchange", fn);
  return () => window.removeEventListener("hashchange", fn);
}

export function useRoute() {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash, () => "");
  return useMemo(() => parseRoute(hash), [hash]);
}
