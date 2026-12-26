// A modal box. Focus moves in and stays in, and goes back on close. It starts below the first header row, so STOP ALL
// stays clickable. It never reacts to Escape: Escape is STOP ALL on every tab.
import { useEffect, useId, useRef } from "react";
import { CloseIcon } from "./icons.jsx";

const FOCUSABLE =
  'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])';
const OVERLAY =
  "fixed inset-x-0 bottom-0 top-16 z-10 flex items-start justify-center overflow-y-auto overscroll-contain bg-sidebar/75 p-4 backdrop-blur-sm sm:p-6";
const BOX = "my-auto w-full animate-enter rounded-2xl border bg-card p-5 shadow-float outline-none sm:p-6";
const EDGE = { warn: "border-warn/60", danger: "border-danger/60" };

export function Dialog({ title, onClose, children, actions, wide = false, tone }) {
  const titleId = useId();
  const box = useRef(null);

  useEffect(() => {
    const opener = document.activeElement;
    box.current?.focus();
    return () => {
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, []);

  function onKeyDown(event) {
    if (event.key !== "Tab") return;
    const items = [...box.current.querySelectorAll(FOCUSABLE)];
    if (items.length === 0) {
      event.preventDefault();
      return;
    }
    const first = items[0];
    const last = items[items.length - 1];
    const active = document.activeElement;
    if (event.shiftKey && (active === first || active === box.current)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && active === last) {
      event.preventDefault();
      first.focus();
    }
  }

  return (
    <div className={OVERLAY}>
      <section
        aria-labelledby={titleId}
        aria-modal="true"
        className={`${BOX} ${wide ? "max-w-[920px]" : "max-w-[560px]"} ${EDGE[tone] ?? "border-line-strong"}`}
        onKeyDown={onKeyDown}
        ref={box}
        role="dialog"
        tabIndex={-1}
      >
        <div className="flex items-start justify-between gap-4">
          <h2 className="font-display text-[26px] leading-tight tracking-title" id={titleId}>
            {title}
          </h2>
          {onClose && (
            <button aria-label="Close" className="ctl size-10 hover:bg-raised" onClick={onClose} type="button">
              <CloseIcon size={18} />
            </button>
          )}
        </div>
        <div className="mt-4 text-[15px]">{children}</div>
        {actions && <div className="mt-5 flex flex-wrap items-center justify-end gap-3">{actions}</div>}
      </section>
    </div>
  );
}
