// Small layout pieces shared by every tab: the eyebrow line, a section head, a card, an empty note, a copy button.
import { useEffect, useRef, useState } from "react";

const EDGE = { warn: "border-warn/60", danger: "border-danger/60", coral: "border-coral/60" };

export function Eyebrow({ children, className = "" }) {
  return <p className={`font-mono text-[12px] text-faint ${className}`}>{children}</p>;
}

export function SectionHead({ title, children }) {
  return (
    <div className="mb-4 flex items-end justify-between gap-4">
      <h2 className="font-display text-[28px] leading-tight tracking-title">{title}</h2>
      {children}
    </div>
  );
}

export function Card({ tone, title, children, actions, id }) {
  return (
    <section className={`rounded-2xl border bg-card p-4 ${EDGE[tone] ?? "border-line"}`} id={id}>
      {(title || actions) && (
        <div className="mb-3 flex items-start justify-between gap-3">
          {title && <h3 className="text-[16px] font-semibold">{title}</h3>}
          {actions && <div className="flex flex-none items-center gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="rounded-2xl border border-dashed border-line-strong px-5 py-8 text-center">
      <p className="font-display text-[20px] tracking-title">{title}</p>
      {children && <div className="mt-1 text-[14px] text-muted">{children}</div>}
    </div>
  );
}

export function CopyButton({ text, label = "Copy" }) {
  const [done, setDone] = useState(null);
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setDone("Copied");
    } catch {
      setDone("Copy failed");
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setDone(null), 1600);
  }
  return (
    <button
      className="rounded-md border border-line-strong px-2.5 py-1 text-[13px] font-medium text-ink hover:border-ink"
      onClick={copy}
      type="button"
    >
      <span aria-live="polite">{done ?? label}</span>
    </button>
  );
}
