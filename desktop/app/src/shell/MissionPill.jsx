// The mission in one line of the header: number, state and time. A click opens the Mission tab.
import { go } from "./route.js";
import { missionPill } from "./status.js";

const LOOK =
  "inline-flex min-h-9 min-w-0 items-center gap-2 rounded-full border px-3.5 font-mono text-[13px] text-ink transition-colors";

export function MissionPill({ mission, startedAt, now }) {
  const text = missionPill(mission, startedAt, now);
  if (!text) return null;
  const over = mission.state === "ended";
  return (
    <button
      className={`${LOOK} ${over ? "border-line bg-card hover:bg-hover" : "border-coral/50 bg-coral/10 hover:bg-coral/20"}`}
      onClick={() => go("mission")}
      title={`${text}. Open the Mission tab.`}
      type="button"
    >
      <span aria-hidden="true" className={`size-2 flex-none rounded-full ${over ? "bg-faint" : "animate-signal bg-coral"}`} />
      <span className="truncate" data-testid="mission-pill">
        {text}
      </span>
    </button>
  );
}
