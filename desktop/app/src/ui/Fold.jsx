// A section that opens and closes with a real button.
import { useState } from "react";

export function Caret({ open }) {
  return (
    <svg aria-hidden="true" className={`size-3.5 flex-none transition-transform duration-150 ${open ? "rotate-90" : ""}`} viewBox="0 0 16 16">
      <path d="M6 3.5 10.5 8 6 12.5" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.8" />
    </svg>
  );
}

export function Fold({ title, open = false, children, count }) {
  const [shown, setShown] = useState(open);
  return (
    <div>
      <button
        aria-expanded={shown}
        className="flex items-center gap-2 text-[14px] font-semibold text-muted hover:text-ink"
        onClick={() => setShown((was) => !was)}
        type="button"
      >
        <Caret open={shown} />
        {title}
        {count !== undefined && count !== null && <span className="font-mono text-[13px] font-normal text-faint">{count}</span>}
      </button>
      {shown && <div className="mt-2">{children}</div>}
    </div>
  );
}
