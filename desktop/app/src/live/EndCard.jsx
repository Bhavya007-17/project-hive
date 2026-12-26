// The end of a mission: how it ended, how long it took, the end checklist, and the log to download.
import { exportUrl } from "../api/exec.js";
import { label, means, values } from "../api/words.js";
import { TONE_TEXT } from "../ui/Chip.jsx";
import { Card } from "../ui/Section.jsx";
import { duration } from "../ui/text.js";

const TONE = { done: "live", needs_person: "warn", unknown: "warn" };
const REASON_TONE = { answered: "text-ink" };
/* No plan came. The row that began the end says why, in the planner's own words. For the other ends it only repeats the reason. */
const NO_PLAN = new Set(["answered", "goal_refused", "not_clear", "no_valid_plan"]);

/* "done" says only that the plan is over. The goal is proved when the box is done without a further word:
   with words the Executive says why there is nothing to do about the box, for example that it was never touched. */
const goalProved = (box) => box?.result === "done" && !box.words;

function Point({ point, found }) {
  return (
    <li className="flex items-baseline justify-between gap-4 border-t border-line py-2 first:border-t-0">
      <div className="min-w-0">
        <p className="text-[14px]" title={label("executive:end_point", point)}>
          {means("executive:end_point", point)}
        </p>
        {found?.words && <p className={`text-[14px] ${found.result === "done" ? "text-muted" : "text-warn"}`}>{found.words}</p>}
      </div>
      <span
        className={`flex-none text-[13px] font-medium ${TONE_TEXT[TONE[found?.result] ?? "warn"]}`}
        title={found && means("executive:end_result", found.result)}
      >
        {label("executive:end_result", found?.result)}
      </span>
    </li>
  );
}

export function EndCard({ mission, log }) {
  const { mission_id, plan, end } = mission;
  const eventOf = (name) => (log ?? []).find((row) => row.mission_id === mission_id && row.event === name);
  const created = eventOf("mission_created");
  const goal = plan?.words ?? created?.message?.words;
  const ended = eventOf("ended");
  const seconds = (ended?.at ?? NaN) - (created?.at ?? NaN);
  const points = new Map((end?.points ?? []).map((entry) => [entry.point, entry]));
  const said = NO_PLAN.has(end?.reason) ? eventOf("ending")?.words : undefined;
  const isDone = end?.reason === "done";
  const tone = isDone && goalProved(points.get("box_state")) ? "text-live" : (REASON_TONE[end?.reason] ?? "text-warn");

  return (
    <Card title="The mission is over">
      <p className={`text-[15px] font-medium ${tone}`}>
        {end ? ((isDone && ended?.words) || means("executive:end_reason", end.reason)) : "The reason is not reported."}
      </p>
      {said && <p className="mt-1 text-[15px]">{said}</p>}
      {goal && <p className="mt-1 text-[14px] text-muted">Goal: {goal}</p>}
      <p className="text-[14px] text-muted">Duration: {duration(seconds)}</p>
      <h4 className="mt-4 text-[14px] font-semibold">End checklist</h4>
      <ul aria-label="End checklist" className="mt-1">
        {values("executive:end_point").map(({ value }) => (
          <Point found={points.get(value)} key={value} point={value} />
        ))}
      </ul>
      <p className="mt-3 text-[14px]">
        <a className="font-medium text-coral underline-offset-4 hover:underline" download href={exportUrl(mission_id)}>
          Download the log
        </a>
      </p>
      <p className="mt-2 text-[14px] text-muted">Type a new goal below.</p>
    </Card>
  );
}
