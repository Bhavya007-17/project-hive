// Short notices for what happened. The last four stay on screen; errors stay until dismissed, notes go after 5 s.
import { useSyncExternalStore } from "react";
import { CloseIcon } from "./icons.jsx";

const SHOWN = 4;
const NOTE_MS = 5000;
const listeners = new Set();
const timers = new Map();
let items = [];
let nextId = 0;

function emit() {
  listeners.forEach((fn) => fn());
}

function dismiss(id) {
  clearTimeout(timers.get(id));
  timers.delete(id);
  items = items.filter((t) => t.id !== id);
  emit();
}

export function toast({ kind = "note", text }) {
  nextId += 1;
  const id = nextId;
  items = [...items, { id, kind, text }].slice(-SHOWN);
  if (kind !== "error") timers.set(id, setTimeout(() => dismiss(id), NOTE_MS));
  emit();
  return id;
}

export function clearToasts() {
  timers.forEach((t) => clearTimeout(t));
  timers.clear();
  items = [];
  emit();
}

function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function ToastRegion() {
  const list = useSyncExternalStore(subscribe, () => items, () => items);
  return (
    <div
      aria-label="Notifications"
      className="pointer-events-none fixed bottom-6 right-6 z-40 flex w-[min(420px,calc(100vw-48px))] flex-col gap-2"
      role="region"
    >
      {list.map((t) => (
        <div
          className={`pointer-events-auto flex animate-fade items-start gap-3 rounded-xl border bg-card px-4 py-3 shadow-float ${
            t.kind === "error" ? "border-danger/60" : "border-line-strong"
          }`}
          key={t.id}
          role={t.kind === "error" ? "alert" : "status"}
        >
          <span aria-hidden="true" className={`mt-1.5 size-2 flex-none rounded-full ${t.kind === "error" ? "bg-danger" : "bg-live"}`} />
          <p className="min-w-0 flex-1 break-words text-[14px] leading-snug text-muted">{t.text}</p>
          <button aria-label="Dismiss" className="ctl size-7 hover:bg-hover" onClick={() => dismiss(t.id)} type="button">
            <CloseIcon size={16} />
          </button>
        </div>
      ))}
    </div>
  );
}
