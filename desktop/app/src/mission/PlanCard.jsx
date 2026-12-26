// The plan as the operator reads it: goal, stages, tasks, what it rests on, and the decision while it waits.
import { approvePlan, editPlan, rejectPlan } from "../api/exec.js";
import { fleetIsOld } from "../live/liveModel.js";
import { Chip } from "../ui/Chip.jsx";
import { Fold } from "../ui/Fold.jsx";
import { clock } from "../ui/text.js";
import { ApprovalForm } from "./ApprovalForm.jsx";
import { PlanChanges } from "./PlanChanges.jsx";
import { CheckList, PlanRow } from "./PlanRow.jsx";
import { planDiff } from "./planDiff.js";

const shortHash = (hash) => hash.replace(/^sha256:/, "").slice(0, 12);

/* The last word of the gateway, minus the time since then. null when no drone of the plan hovers. */
function hoverLeft(plan, fleet, now) {
  const names = new Set(plan.tasks.map((task) => task.robot_id));
  const field = fleet?.robots?.find((robot) => names.has(robot.robot_id) && Number.isFinite(robot.hover_left_s?.value))?.hover_left_s;
  if (!field) return null;
  return Math.max(0, field.value - Math.max(0, (now ?? field.seen_at) - field.seen_at));
}

/* Robots of the plan that stand under a stop now. One line for all of them, not one mark for each task. */
function StoppedLine({ plan, fleet, now }) {
  if (fleetIsOld(fleet, now)) return <p className="text-[14px] text-warn">The stops are not known now.</p>;
  const names = new Set(plan.tasks.map((task) => task.robot_id));
  const stopped = (fleet?.robots ?? []).filter((robot) => names.has(robot.robot_id) && (robot.stop?.value ?? "none") !== "none");
  if (stopped.length === 0) return null;
  return (
    <p className="text-[14px] text-warn">
      Under a stop now:{" "}
      {stopped.map(({ robot_id, stop }) => (stop.value === "unknown" ? `${robot_id} (unknown)` : robot_id)).join(", ")}.
    </p>
  );
}

function Tasks({ plan, stage, changes, mission, waiting, short }) {
  const lines = !waiting && mission?.plan?.plan_version === plan.plan_version ? mission.tasks : null;
  return (
    <ul aria-label={`Tasks of stage ${stage.stage}`} className="divide-y divide-line">
      {plan.tasks
        .filter((task) => task.stage === stage.stage)
        .map((task) => (
          <PlanRow
            changed={changes?.get(task.task_id)}
            goalChecks={plan.goal_checks}
            key={task.task_id}
            short={short}
            state={lines?.find((line) => line.task_id === task.task_id)}
            task={task}
          />
        ))}
    </ul>
  );
}

function StageTitle({ stage }) {
  return (
    <h4 className="text-[15px] font-semibold">
      Stage {stage.stage}: {stage.words}
    </h4>
  );
}

function Versions({ versions }) {
  const rows = [
    ...versions.packages.map((entry) => [`Package of ${entry.robot_id}`, shortHash(entry.package_hash)]),
    ["Margins", versions.margins_version],
    ["Checks", versions.checks_version],
    ["Zones", shortHash(versions.zones_hash)],
    ["Layout rules", versions.arena_rules],
    ["Rules for changes", versions.envelope_rules],
    ["Planner", versions.planner],
    ...versions.agent_models.map((model) => ["Agent model", model]),
  ];
  return (
    <Fold title="What this plan rests on">
      <dl className="grid gap-x-4 gap-y-1 text-[14px] sm:grid-cols-[11rem_minmax(0,1fr)]">
        {rows.map(([name, value], i) => (
          <div className="contents" key={i}>
            <dt className="text-faint">{name}</dt>
            <dd className="break-words font-mono text-[13px] leading-6 text-muted">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-2 text-[14px] text-faint">When any of this changes, the approval is void.</p>
    </Fold>
  );
}

function Body({ plan, previous, mission, waiting, reason }) {
  const changes = previous ? new Map(planDiff(previous, plan).changed.map((entry) => [entry.task_id, entry.fields])) : null;
  const shared = { plan, changes, mission, waiting };
  const preview = plan.stages.filter((stage) => stage.preview);
  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <p className="break-words text-[16px]">{plan.words}</p>
        <p className="text-[14px] font-semibold text-muted">Done means:</p>
        <div className="text-[14px] text-muted">
          <CheckList checks={plan.goal_checks} goalChecks={plan.goal_checks} name="Done means" />
        </div>
      </div>

      {previous && <PlanChanges plan={plan} previous={previous} reason={reason} />}

      {plan.stages
        .filter((stage) => !stage.preview)
        .map((stage) => (
          <section key={stage.stage}>
            <StageTitle stage={stage} />
            <Tasks {...shared} stage={stage} />
          </section>
        ))}

      {preview.length > 0 && (
        <section aria-label="Likely next stage" className="rounded-xl border border-dashed border-line-strong px-4 py-3">
          <p className="text-[14px] text-muted">Likely next stage. Not part of what starts now; it may change.</p>
          {preview.map((stage) => (
            <div className="mt-4" key={stage.stage}>
              <StageTitle stage={stage} />
              <Tasks {...shared} short stage={stage} />
            </div>
          ))}
        </section>
      )}

      <div className="text-[14px]">
        <p className="font-semibold">What Hive cannot prove</p>
        {plan.cannot_prove.length === 0 ? (
          <p className="text-muted">The plan lists nothing.</p>
        ) : (
          <ul aria-label="What Hive cannot prove" className="list-disc pl-5 text-warn">
            {plan.cannot_prove.map((words) => (
              <li key={words}>{words}</li>
            ))}
          </ul>
        )}
      </div>

      <Versions versions={plan.versions} />
    </div>
  );
}

/**
 * waiting: the plan waits for the operator. readOnly: no decision here, and the plan is folded.
 * reason: why this version was made. ends: rejecting it ends the mission. disabled: the Executive does not answer.
 */
export function PlanCard({ plan, previous, mission, fleet, now, waiting, readOnly, reason, ends, disabled }) {
  const asks = waiting && !readOnly;
  const body = <Body mission={mission} plan={plan} previous={previous} reason={reason} waiting={asks} />;
  const count = `${plan.tasks.length} ${plan.tasks.length === 1 ? "task" : "tasks"}`;
  if (!asks) {
    return (
      <section aria-label={`Plan ${plan.plan_version}`} className="rounded-2xl border border-line bg-card px-4 py-3 sm:px-5">
        <Fold count={count} title={`Plan ${plan.plan_version}`}>
          {body}
        </Fold>
      </section>
    );
  }
  return (
    <section
      aria-label={`Plan ${plan.plan_version}`}
      className="space-y-5 rounded-2xl border border-coral/70 bg-card px-4 py-4 shadow-glow sm:px-5"
    >
      <header className="flex flex-wrap items-center gap-3">
        <h3 className="font-display text-[22px] tracking-title">Plan {plan.plan_version}</h3>
        <Chip tone="coral">Waits for your approval</Chip>
        <span className="text-[13px] text-faint">
          {count}, made at {clock(plan.made_at)}
        </span>
      </header>
      {body}
      <div className="space-y-4 border-t border-line pt-4">
        <StoppedLine fleet={fleet} now={now} plan={plan} />
        <ApprovalForm
          disabled={disabled}
          ends={ends}
          hoverLeft={hoverLeft(plan, fleet, now)}
          key={plan.digest}
          mission={mission}
          onApprove={(choice) => approvePlan(plan, choice)}
          onEdit={(words) => editPlan(plan, words)}
          onReject={(words) => rejectPlan(plan, words)}
          plan={plan}
        />
      </div>
    </section>
  );
}
