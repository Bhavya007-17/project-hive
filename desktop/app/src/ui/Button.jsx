// The one button. Real <button>; says why when it is disabled; shows a spinner while its action runs.
import { useId } from "react";
import { Spinner } from "./icons.jsx";

const KINDS = {
  primary: "btn btn-primary",
  secondary: "btn btn-secondary",
  danger: "btn btn-danger",
  quiet: "btn text-muted hover:bg-raised hover:text-ink",
};

export function Button({ kind = "secondary", busy = false, disabled = false, reason, onClick, children, ...rest }) {
  const reasonId = useId();
  const off = disabled || busy;
  const why = disabled && reason ? reason : null;
  const button = (
    <button
      type="button"
      {...rest}
      aria-busy={busy || undefined}
      aria-describedby={why ? reasonId : rest["aria-describedby"]}
      className={`${KINDS[kind] ?? KINDS.secondary} ${rest.className ?? ""}`}
      disabled={off}
      onClick={off ? undefined : onClick}
      title={why ?? rest.title}
    >
      {busy && <Spinner size={16} />}
      {children}
    </button>
  );
  if (!why) return button;
  return (
    <span className="inline-flex flex-col items-start gap-1">
      {button}
      <span className="text-[13px] text-faint" id={reasonId}>
        {why}
      </span>
    </span>
  );
}
