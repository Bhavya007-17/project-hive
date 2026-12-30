// A line of the thread for a repair: what went wrong, what Hive does about it, and the two buttons that stop it.
import { suspendMission } from "../api/exec.js";
import { useMission } from "../api/hooks.js";
import { useAction } from "../api/useAction.js";
import { label, means } from "../api/words.js";
import { stopAll } from "../stop/useStop.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";
import { ago, clock } from "../ui/text.js";
import { answeredBy, budgetLeft } from "./liveModel.js";

const HOLD = "Hold and ask me";

/* The thread passes only the event. Whether it is the newest repair, and what is left of the budget, stands in the store. */
function useNewest(event) {
  const { state, log, conn } = useMission();
  const newest = log.findLast((row) => row.event === "recovery");
  const running = state?.mission_id === event.mission_id && newest?.seq === event.seq;
  return { mission: running ? state : null, down: conn.up === false };
}

function decidedWords(event) {
  const by = answeredBy(event);
  if (by === "code") return "Hive decided this from facts.";
  if (by === "model") return "The Executive's model decided this.";
  return `Decided by ${by ?? "nobody that the log names"}.`;
}

export function RepairNotice({ event, now }) {
  const { mission, down } = useNewest(event);
  const { run, busy, error } = useAction();
  const inside = event.decided_by === "envelope";
  const budget = mission && budgetLeft(event.class, mission.budgets_left);

  return (
    <Card title={inside ? "Applied inside your approval" : "Something went wrong"} tone={inside ? "coral" : "warn"}>
      <p className="text-[15px]">{event.words}</p>
      <p className="mt-1 text-[14px] text-muted">
        {label("executive:reason_code", event.reason)}: {means("executive:reason_code", event.reason)}
      </p>
      <p className="text-[14px] text-muted">{means("executive:recovery_class", event.class)}</p>
      {!inside && <p className="text-[14px] text-muted">{decidedWords(event)}</p>}
      {budget && <p className="text-[14px] text-muted">Repairs of this kind left: {budget.left}</p>}
      <p className="mt-1 text-[13px] text-faint">
        {clock(event.at)}, {ago(event.at, now)}
      </p>
      {inside && mission?.state === "executing" && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <Button kind="danger" onClick={() => stopAll()} title="Stops every robot, the same as STOP ALL">
            Stop
          </Button>
          <Button busy={busy} disabled={down} onClick={() => run(() => suspendMission(HOLD))}>
            {HOLD}
          </Button>
        </div>
      )}
      {error && (
        <div className="mt-3">
          <ActionError error={error} />
        </div>
      )}
    </Card>
  );
}
