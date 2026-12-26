// A step that only a person can do, with Done and Can't. Hive checks the result itself, so Done alone never ends the step.
import { useState } from "react";
import { stepCannot, stepDone } from "../api/exec.js";
import { serverNow } from "../api/time.js";
import { useAction } from "../api/useAction.js";
import { means } from "../api/words.js";
import { href } from "../shell/route.js";
import { PersonStep } from "../ui/PersonStep.jsx";
import { clock } from "../ui/text.js";
import { isStopped } from "./liveModel.js";

/* These two steps switch a robot off or carry it, so its stop latches: a person re-arms it afterwards. */
const REARM_AFTER = new Set(["place_robot", "swap_battery"]);
const ROBOT = /^[a-z]+-[0-9]{2}$/;

/* The person walks up to the robot, so the card says "stopped" only while the robot is. */
function RearmOrder({ robots, stopped }) {
  return (
    <div className="mt-3 text-[14px]">
      {stopped && <p className="text-muted">The robot is stopped now. That is expected.</p>}
      <ol className="mt-1 list-decimal pl-5">
        <li>Do it.</li>
        <li>Press Done.</li>
        <li>
          Look at the robot and re-arm it in the Fleet tab.
          {robots.map((id) => (
            <a className="ml-2 font-medium text-coral underline-offset-4 hover:underline" href={href("fleet", id)} key={id}>
              Open {id}
            </a>
          ))}
        </li>
      </ol>
    </div>
  );
}

/* What the floor check found, so that the person knows which boxes to move. */
function brokenRules(arena) {
  return (arena?.rules ?? []).filter((rule) => rule.verdict !== "proved").map((rule) => rule.words ?? means("executive:arena_rule", rule.rule));
}

/* When a person pressed Done for the step that is shown now. The Executive logs a row when it shows the step, and one with the
   name of the person on Done, so the card still knows it after a visit to the Fleet tab. A row "recovery" says that the step
   is not proved: then nothing is checked until the next Done. */
function doneTime(taskId, log, clicked) {
  const last = log.findLast((event) => (event.event === "person_step" || event.event === "recovery") && event.task_id === taskId);
  if (last?.event === "person_step" && last.operator_name) return last.at;
  return clicked !== null && !(last?.at > clicked) ? clicked : null;
}

export function StepCard({ task, mission, log = [], fleet, disabled = false }) {
  const { run, busy, error } = useAction();
  const [clicked, setClicked] = useState(null);
  const { step, about = [] } = task.person;
  const robots = about.filter((id) => ROBOT.test(id));
  const doneAt = mission?.state === "executing" ? doneTime(task.task_id, log, clicked) : null; // in no other state it checks a step
  const lines = about.length > 0 ? [`About: ${about.join(", ")}`] : [];

  async function done() {
    if (await run(() => stepDone(task.task_id))) setClicked(serverNow());
  }

  return (
    <PersonStep
      about={step === "fix_layout" ? [...lines, ...brokenRules(mission?.arena)] : lines}
      busy={busy}
      disabled={disabled}
      error={error}
      onCannot={(words) => run(() => stepCannot(task.task_id, words))}
      onDone={done}
      title={means("executive:person_step", step)}
      words={task.words}
    >
      {REARM_AFTER.has(step) && <RearmOrder robots={robots} stopped={robots.some((id) => isStopped(fleet, id))} />}
      {doneAt !== null && (
        <p className="mt-3 text-[14px] font-medium" role="status">
          Done at {clock(doneAt).slice(0, 5)}. Hive checks it now.
        </p>
      )}
    </PersonStep>
  );
}
