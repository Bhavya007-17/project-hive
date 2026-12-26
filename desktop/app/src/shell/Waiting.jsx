// The bell: how many things wait for a person, and the list of them. A click on one opens the place that has its buttons.
import { useEffect, useRef, useState } from "react";
import { BellIcon } from "../ui/icons.jsx";
import { go } from "./route.js";

const LIST =
  "absolute inset-x-0 top-full z-30 max-h-[60dvh] overflow-y-auto rounded-b-xl border border-line bg-raised p-3 shadow-float " +
  "sm:left-auto sm:right-4 sm:mt-2 sm:w-[380px] sm:rounded-xl";

export function Waiting({ items, blocked = false }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    function onPointerDown(event) {
      if (!box.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  function choose(item) {
    setOpen(false);
    go(...item.route);
  }

  return (
    <div className="flex-none" ref={box}>
      <button
        aria-expanded={open}
        aria-label={items.length ? `Waiting for you: ${items.length}` : "Nothing waits for you"}
        className="ctl relative size-10 hover:bg-raised"
        onClick={() => setOpen(!open)}
        type="button"
      >
        <BellIcon size={19} />
        {items.length > 0 && (
          <span
            className="absolute -right-0.5 -top-0.5 min-w-5 rounded-full bg-coral px-1 text-center font-mono text-[13px] font-semibold leading-5 text-coral-ink"
            data-testid="waiting-count"
          >
            {items.length}
          </span>
        )}
      </button>
      {open && (
        <section aria-label="Waiting for you" className={LIST}>
          {items.length === 0 && <p className="px-2 py-1 text-[14px] text-muted">Nothing waits for you.</p>}
          <ul className="grid gap-1">
            {items.map((item) => (
              <li key={item.id}>
                <button className="w-full rounded-lg px-2 py-2 text-left hover:bg-hover" onClick={() => choose(item)} type="button">
                  <span className="block text-[15px] font-medium text-ink">{item.title}</span>
                  <span className="block text-[14px] leading-snug text-muted">{item.words}</span>
                </button>
              </li>
            ))}
          </ul>
          {blocked && <p className="mt-2 border-t border-line px-2 pt-2 text-[13px] text-warn">Notifications are off in this browser.</p>}
        </section>
      )}
    </div>
  );
}
