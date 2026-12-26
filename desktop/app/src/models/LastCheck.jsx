// The newest check of a model: passed or failed, how long it took, when, and what the service said.
import { ago, clock, duration, number } from "../ui/text.js";

const length = (s) => (s < 60 ? number(s, "s", 1) : duration(s));

export function LastCheck({ check, now }) {
  if (!check) return <p className="text-[14px] text-warn">Never tested</p>;
  const { passed, at, took_s: took, words, version_seen: version } = check;
  return (
    <div
      aria-label="Last check"
      className={`rounded-xl border px-4 py-3 text-[14px] ${passed ? "border-live/40 bg-live/8" : "border-danger/50 bg-danger/10"}`}
      role="group"
    >
      <p>
        <span className={`font-semibold ${passed ? "text-live" : "text-danger"}`}>{passed ? "Passed" : "Failed"}</span>{" "}
        <span className="text-muted" title={clock(at)}>
          {ago(at, now)}
          {took !== undefined && `, took ${length(took)}`}
        </span>
      </p>
      {words && <p className="mt-1 break-words">{words}</p>}
      {version && <p className="mt-1 break-words text-[13px] text-muted">Version: {version}</p>}
    </div>
  );
}
