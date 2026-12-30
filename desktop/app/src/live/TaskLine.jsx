// One task of the running mission: who does it, where it stands, why it failed, and its proof.
import { label, means, word } from "../api/words.js";
import { Chip } from "../ui/Chip.jsx";
import { taskName } from "../ui/text.js";
import { ProofLine } from "./ProofLine.jsx";

const TASK_TONE = { waiting: "faint", running: "coral", done: "live", failed: "danger", interrupted: "warn", skipped: "faint" };
const ATTEMPT_TONE = {
  submitted: "muted",
  working: "coral",
  input_required: "warn",
  completed: "muted",
  failed: "danger",
  rejected: "danger",
  canceled: "muted",
};

function TaskState({ state }) {
  if (state === undefined) return <Chip tone="warn">not reported</Chip>;
  return (
    <Chip dot pulse={state === "running"} title={means("executive:task_state", state)} tone={TASK_TONE[state] ?? "warn"}>
      {label("executive:task_state", state)}
    </Chip>
  );
}

function AttemptState({ line }) {
  const state = line.attempt_state;
  if (state === undefined) return null;
  const title = means("executive:attempt_state", state);
  if (state === "unknown") {
    return (
      <Chip title={title} tone="warn">
        Unknown. Not failed.
      </Chip>
    );
  }
  if (state === "completed" && line.state === "done") return null;
  if (state === "completed" && line.state === "running") {
    return (
      <Chip title={title} tone="warn">
        Says it is done, proof not accepted yet
      </Chip>
    );
  }
  return (
    <Chip title={title} tone={ATTEMPT_TONE[state] ?? "warn"}>
      {label("executive:attempt_state", state)}
    </Chip>
  );
}

function Failure({ reason }) {
  if (!reason) return <p className="mt-1 text-[14px] text-warn">The reason is not reported.</p>;
  const entry = word("executive:reason_code", reason);
  return (
    <div className="mt-1 text-[14px]">
      <p className="text-danger">
        {label("executive:reason_code", reason)}: {entry.means}
      </p>
      {entry.class && <p className="text-muted">{means("executive:recovery_class", entry.class)}</p>}
    </div>
  );
}

export function TaskLine({ task, line, now, missionId, onWhy }) {
  const id = task?.task_id ?? line.task_id;
  const who = task?.kind === "person" ? "A person" : task?.robot_id;
  const title = `${missionId} ${taskName(id)}: ${task?.words ?? "evidence"}`;
  return (
    <li className="py-3" data-state={line?.state} data-testid={`task-${id}`}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="font-mono text-[13px] font-semibold text-ink">{taskName(id)}</span>
        {who && <span className="text-[14px] text-muted">{who}</span>}
        <span className="ml-auto flex flex-wrap items-center gap-2">
          {line && <AttemptState line={line} />}
          <TaskState state={line?.state} />
        </span>
      </div>
      <p className="mt-1 text-[15px] leading-snug">{task ? task.words : "This task is not in the plan on this screen."}</p>
      {line?.state === "failed" && <Failure reason={line.reason} />}
      <ProofLine now={now} onWhy={onWhy && ((evidence) => onWhy({ title, evidence }))} proof={line?.proof} />
    </li>
  );
}
