// One task of a plan: its name, who does it, what it is, and how Hive proves it.
import { label, means } from "../api/words.js";
import { Chip } from "../ui/Chip.jsx";
import { Fold } from "../ui/Fold.jsx";
import { taskName, taskNames } from "../ui/text.js";
import { checkWords, needsWords, placeWords, skippedWords } from "./planText.js";

export function CheckList({ checks, goalChecks, name }) {
  return (
    <ul aria-label={name} className="list-disc space-y-0.5 pl-5 marker:text-faint">
      {checks.map((check, i) => (
        <li className="break-words" key={i} title={means("executive:check", check.pred)}>
          {checkWords(check, goalChecks)}
        </li>
      ))}
    </ul>
  );
}

function Details({ task, goalChecks }) {
  const order = [
    task.after?.length ? `After ${taskNames(task.after)}.` : "",
    skippedWords(task),
    needsWords(task),
    placeWords(task),
  ].filter(Boolean);
  return (
    <div className="space-y-1 text-[14px] text-muted">
      <p>Done when:</p>
      <CheckList checks={task.success} goalChecks={goalChecks} name={`${taskName(task.task_id)} is done when`} />
      {task.why_robot && <p>{task.why_robot}</p>}
      {order.length > 0 && <p className="text-faint">{order.join(" ")}</p>}
    </div>
  );
}

/**
 * state: the task's line of the mission state, or left out before the plan runs. changed: the names of changed fields.
 * short: the details stay behind a button, for the stages that do not start now.
 */
export function PlanRow({ task, state, changed, goalChecks = [], short = false }) {
  const details = <Details goalChecks={goalChecks} task={task} />;
  return (
    <li className="gap-4 py-3 sm:grid sm:grid-cols-[3rem_7rem_minmax(0,1fr)]" data-task={task.task_id}>
      <p className="font-mono text-[14px] text-faint">{taskName(task.task_id)}</p>
      <p className="text-[14px] text-muted">{task.kind === "person" ? "Person" : (task.robot_id ?? "not reported")}</p>
      <div className="min-w-0 space-y-1.5">
        <p className="break-words text-[15px]">{task.words}</p>
        {(state || changed?.length > 0) && (
          <div className="flex flex-wrap gap-2">
            {state && <Chip title={means("executive:task_state", state.state)}>{label("executive:task_state", state.state)}</Chip>}
            {changed?.length > 0 && <Chip tone="coral">Changed</Chip>}
          </div>
        )}
        {short ? <Fold title="Details">{details}</Fold> : details}
      </div>
    </li>
  );
}
