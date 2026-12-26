// Says whether the Executive and the fleet service answer. Pointing at it or focusing it lists what does not.
const POPOVER =
  "pointer-events-none invisible absolute right-0 top-full z-30 mt-2 w-max max-w-[320px] rounded-xl border border-line bg-raised " +
  "px-3.5 py-2.5 text-[13px] leading-snug text-ink opacity-0 shadow-float transition-opacity group-focus-within:visible " +
  "group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100";

export function LiveDot({ live }) {
  const word = live.ok ? "LIVE" : "NOT LIVE";
  return (
    <span className="group relative flex-none">
      <span
        aria-label={`${word}: ${live.text}`}
        className={
          "inline-flex min-h-9 cursor-default items-center gap-2 whitespace-nowrap rounded-full px-1.5 font-mono text-[13px] " +
          `font-semibold tracking-wide sm:px-2.5 ${live.ok ? "text-ink" : "text-warn"}`
        }
        role="status"
        tabIndex={0}
      >
        <span
          aria-hidden="true"
          className={`size-2.5 flex-none rounded-full ${live.ok ? "bg-live" : "bg-warn"}`}
          data-testid="live-dot"
        />
        {word}
      </span>
      <span className={POPOVER} data-testid="live-list">
        {live.ok ? (
          live.text
        ) : (
          <>
            <span className="font-semibold">Not everything is up</span>
            {live.down.map(({ service, words }) => (
              <span className="mt-1.5 block" key={service}>
                {words}
              </span>
            ))}
          </>
        )}
      </span>
    </span>
  );
}
