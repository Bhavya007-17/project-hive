// A small status chip. The tone sets the colour; the words always say the same thing as the colour.
export const TONE_TEXT = {
  live: "text-live",
  warn: "text-warn",
  danger: "text-danger",
  muted: "text-muted",
  faint: "text-faint",
  coral: "text-coral",
};

export const TONE_DOT = {
  live: "bg-live",
  warn: "bg-warn",
  danger: "bg-danger",
  muted: "bg-muted",
  faint: "bg-faint",
  coral: "bg-coral",
};

export function Chip({ tone = "muted", dot = false, pulse = false, title, children }) {
  return (
    <span className={`chip cursor-default text-[13px] hover:bg-raised ${TONE_TEXT[tone] ?? TONE_TEXT.muted}`} title={title}>
      {dot && (
        <span
          aria-hidden="true"
          className={`size-2 flex-none rounded-full ${TONE_DOT[tone] ?? TONE_DOT.muted} ${pulse ? "animate-pulse" : ""}`}
        />
      )}
      {children}
    </span>
  );
}
