// The mission while it runs and after it: what needs a person first, then the stages with their tasks and proofs.
import { useState } from "react";
import { suspendMission } from "../api/exec.js";
import { useAction } from "../api/useAction.js";
import { label, means } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Fold } from "../ui/Fold.jsx";
import { Card } from "../ui/Section.jsx";
import { AskCard } from "./AskCard.jsx";
import { EndCard } from "./EndCard.jsx";
import { HandoffCard } from "./HandoffCard.jsx";
import { HandUpCard } from "./HandUpCard.jsx";
import { approvedPlan, deckHandoff, fleetIsOld, newestProof, stageStates, stoppedRobots, taskRows } from "./liveModel.js";
import { StageStrip } from "./StageStrip.jsx";
import { StepCard } from "./StepCard.jsx";
import { EndMissionButton, RobotsNotReady, SuspendedCard } from "./SuspendedCard.jsx";
import { TaskLine } from "./TaskLine.jsx";
import { WhyDialog } from "./WhyDialog.jsx";

const HOLD = "Hold and ask me";
const OPEN_STAGE = new Set(["running", "failed", "interrupted"]);
const CAN_HOLD = new Set(["executing", "recovering", "fresh_look"]);

/* One plain line for the states that have no card of their own. */
function Headline({ mission, log }) {
  const { state, ask } = mission;
  let words = means("executive:mission_state", state);
  if (state === "executing") return null;
  if (state === "fresh_look") words = "Looking again before going on.";
  if (state === "ending") {
    const row = log.findLast((event) => event.event === "ending");
    const landing = mission.tasks?.find((line) => line.task_id === row?.task_id);
    // The row names a robot only when a drone still flies. Nothing reports when one that lands by itself is down.
    words = row?.robot_id && landing?.state !== "done" ? row.words : "The end checklist runs.";
  }
  if (state === "recovering") {
    if (ask) return null;
    words = log.findLast((event) => event.event === "recovery")?.words ?? words;
  }
  return (
    <p className="text-[15px] text-muted" role="status">
      {words}
    </p>
  );
}

function RearmCard({ robots }) {
  return (
    <Card title={robots.length === 1 ? "A robot is still stopped" : "Robots are still stopped"} tone="warn">
      <p className="text-[15px]">Look at each robot and re-arm it. Its next task starts only after that.</p>
      <RobotsNotReady robots={robots} />
    </Card>
  );
}

function Controls({ disabled }) {
  const { run, busy, error } = useAction();
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-3">
        <Button busy={busy} disabled={disabled} onClick={() => run(() => suspendMission(HOLD))}>
          {HOLD}
        </Button>
        <EndMissionButton disabled={disabled} kind="quiet" />
      </div>
      <ActionError error={error} />
    </div>
  );
}

/* These two never ran in this plan. An earlier plan may have proved a task with the same number. */
const NOT_RUN = new Set(["waiting", "skipped"]);

/* A proof is in the state only when the Executive sends it there. The log has it in every case. */
function withProof({ task, line }, log) {
  if (!line) return null;
  return { ...line, proof: NOT_RUN.has(line.state) ? undefined : newestProof(line.task_id, line, log, task) };
}

function Tasks({ rows, log, now, missionId, onWhy }) {
  return (
    <ul className="divide-y divide-line">
      {rows.map(({ task, line }) => {
        const id = task?.task_id ?? line.task_id;
        return <TaskLine key={id} line={withProof({ task, line }, log)} missionId={missionId} now={now} onWhy={onWhy} task={task} />;
      })}
    </ul>
  );
}

/* A plan that was made again leaves out what was done before it. The words of those tasks are in the earlier plans. */
function earlierRows(plan, plans, tasks) {
  const known = new Map(plans.flatMap((version) => version.tasks).map((task) => [task.task_id, task]));
  return taskRows(plan, tasks)
    .filter((row) => !row.task)
    .map(({ line }) => ({ task: known.get(line.task_id) ?? null, line }));
}

function Stages({ plan, plans, tasks, ...rest }) {
  const earlier = earlierRows(plan, plans, tasks);
  return (
    <div className="space-y-4">
      {stageStates(plan, tasks).map(({ stage, state, rows, finished }) => (
        <Fold
          count={`${finished} of ${rows.length}`}
          key={`${stage.stage} ${OPEN_STAGE.has(state)}`}
          open={OPEN_STAGE.has(state)}
          title={`${stage.stage}. ${stage.words}`}
        >
          <Tasks rows={rows} {...rest} />
        </Fold>
      ))}
      {earlier.length > 0 && (
        <Fold count={earlier.length} open={!plan || earlier.some((row) => OPEN_STAGE.has(row.line.state))} title={plan ? "Tasks of an earlier plan" : "Tasks"}>
          <Tasks rows={earlier} {...rest} />
        </Fold>
      )}
    </div>
  );
}

const OVER = new Set(["done", "skipped"]);
const BEGUN = new Set(["running", "failed", "done"]);

/*
 * The loading of the mule is worth a card while it goes on, or while somebody holds a right that a person may have to free.
 * A stop marks every waiting task "interrupted", so that state alone does not say that the loading began: an attempt does.
 */
function handoffToShow(mission, plan) {
  const rows = deckHandoff(plan, mission.tasks, mission.grants)?.tasks ?? [];
  const open = rows.some((row) => !OVER.has(row.line?.state ?? "waiting"));
  const goesOn = open && rows.some((row) => row.line?.attempt_id || BEGUN.has(row.line?.state));
  const deckHeld = mission.grants?.some((grant) => grant.resource === "mule_deck");
  const motionHeld = mission.state === "suspended" && mission.grants?.some((grant) => grant.resource === "motion");
  if (!goesOn && !deckHeld && !motionHeld) return null;
  return { tasks: goesOn || deckHeld ? rows : [] };
}

/* When the robot asked: the state does not say it, the log does. */
const askedAt = (attemptId, log) => log.findLast((event) => event.event === "agent_event" && event.attempt_id === attemptId)?.at;

function runningSteps(plan, tasks) {
  return taskRows(plan, tasks).filter(({ task, line }) => task?.kind === "person" && line?.state === "running");
}

export function LiveMission({ mission, log = [], plans = [], fleet, now, disabled = false }) {
  const [why, setWhy] = useState(null);
  const { mission_id: missionId, state, ask, hand_ups = [] } = mission;
  const own = log.filter((event) => event.mission_id === missionId);
  const plan = approvedPlan(mission, plans, own);
  const tasks = plan || !mission.plan ? mission.tasks : []; // a plan that nobody approved brings no tasks
  const over = state === "ended";
  const handoff = over ? null : handoffToShow(mission, plan);
  const heard = fleetIsOld(fleet, now) ? null : fleet; // an old status says nothing about now
  const stopped = stoppedRobots(mission, plan, heard, own);

  return (
    <div className="space-y-5" data-state={state}>
      {over && <EndCard log={own} mission={mission} />}
      {!over && state !== "suspended" && <Headline log={own} mission={mission} />}
      {state === "suspended" && (
        <SuspendedCard disabled={disabled} fleet={fleet} key={mission.suspend_cause} log={own} mission={mission} now={now} plan={plan} />
      )}
      {stopped.length > 0 && <RearmCard robots={stopped} />}
      {!over && ask && <AskCard ask={ask} disabled={disabled} key={`${ask.reason} ${ask.task_id}`} missionId={missionId} />}
      {!over &&
        hand_ups.map((item) => (
          <HandUpCard
            disabled={disabled}
            item={item}
            key={item.attempt_id}
            mission={mission}
            missionId={missionId}
            now={now}
            since={askedAt(item.attempt_id, own)}
          />
        ))}
      {!over &&
        runningSteps(plan, tasks).map(({ task }) => (
          <StepCard disabled={disabled} fleet={heard} key={task.task_id} log={own} mission={mission} plan={plan} task={task} />
        ))}
      {handoff && <HandoffCard disabled={disabled} fleet={fleet} grants={mission.grants} mission={mission} tasks={handoff.tasks} />}
      <StageStrip plan={plan} tasks={tasks} />
      {!plan && !mission.plan && !tasks?.length && !over && (
        <Card title={label("executive:mission_state", state)}>
          <p className="text-[14px] text-muted">The plan is not reported yet. The tasks appear here when it comes.</p>
        </Card>
      )}
      <Stages log={own} missionId={missionId} now={now} onWhy={setWhy} plan={plan} plans={plans} tasks={tasks} />
      {CAN_HOLD.has(state) && !ask && <Controls disabled={disabled} />}
      {why && <WhyDialog evidence={why.evidence} missionId={missionId} onClose={() => setWhy(null)} title={why.title} />}
    </div>
  );
}
