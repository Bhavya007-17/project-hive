// All robots with their state, and on top the runs that are still open.
import { getDrift } from "../api/composer.js";
import { useRobots } from "../api/hooks.js";
import { useRequest } from "../api/useRequest.js";
import { label, means } from "../api/words.js";
import { go, href } from "../shell/route.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Chip } from "../ui/Chip.jsx";
import { Fold } from "../ui/Fold.jsx";
import { Card, Empty, SectionHead } from "../ui/Section.jsx";
import { ago } from "../ui/text.js";
import { DriftCard } from "./DriftCard.jsx";
import { isOver } from "./reviewModel.js";

const LINK = "font-semibold underline decoration-line-strong underline-offset-4 hover:decoration-ink";

export function RobotState({ record }) {
  return (
    <Chip title={means("onboarding:robot_state", record.state)} tone={record.state === "live" ? "live" : "muted"}>
      {label("onboarding:robot_state", record.state)}
    </Chip>
  );
}

/** The drift report of one robot. It is asked for again when the record changes and when the Composer is back. */
export function useDrift(record) {
  const { conn } = useRobots();
  const { robot_id, version, changed_at, run_id, paused } = record;
  return useRequest(({ signal }) => getDrift(robot_id, { signal }), [robot_id, version, changed_at, run_id, paused.length, conn.up === false]);
}

export function Paused({ paused }) {
  if (paused.length === 0) return null;
  return (
    <ul className="mt-2 space-y-1 text-[14px] text-warn">
      {paused.map(({ skill, says }) => (
        <li key={skill}>
          {label("package:skill", skill)} is paused. {says}
        </li>
      ))}
    </ul>
  );
}

function RobotRow({ record, now }) {
  const { data: drift, error } = useDrift(record);
  const { robot_id, state, version, changed_at, paused, no_commands } = record;
  return (
    <li className="space-y-3 rounded-2xl border border-line bg-card p-4">
      <div className="relative rounded-lg">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-[18px] font-semibold">
            {/* The link covers the whole head of the card. */}
            <a className="after:absolute after:inset-0" href={href("composer", "robot", robot_id)}>
              {robot_id}
            </a>
          </h3>
          <RobotState record={record} />
        </div>
        <p className="mt-1 text-[14px] text-muted">{means("onboarding:robot_state", state)}</p>
        <p className="mt-1 text-[13px] text-faint">
          {version === undefined ? "No approved version" : `Version ${version}`}, changed {ago(changed_at, now)}
        </p>
        {no_commands && <p className="mt-2 text-[14px] text-warn">Hive only reads it: {no_commands}</p>}
        <Paused paused={paused} />
      </div>
      <DriftCard drift={drift} />
      {error && error.kind !== "down" && <ActionError error={error} />}
    </li>
  );
}

function OpenRun({ run, now }) {
  return (
    <Card
      actions={
        <a className="btn btn-secondary" href={href("composer", "run", run.run_id)}>
          Open run {run.run_id}
        </a>
      }
      title={`Adding ${run.robot_id}`}
      tone="coral"
    >
      <p className="text-[14px]">
        <Chip>{label("onboarding:run_state", run.state)}</Chip>
        <span className="ml-3 text-[13px] text-faint">{ago(run.changed_at, now)}</span>
      </p>
      <p className="mt-2 text-[14px] text-muted">{run.says ?? means("onboarding:run_state", run.state)}</p>
      {run.waits_for && <p className="mt-1 text-[14px] text-warn">{means("onboarding:wait_reason", run.waits_for)}</p>}
    </Card>
  );
}

export function RobotList({ robots, runs, now }) {
  const open = (runs ?? []).filter((run) => !isOver(run));
  const over = (runs ?? []).filter(isOver);
  return (
    <div className="space-y-5">
      <SectionHead title="Robots">
        <Button kind={robots?.length ? "secondary" : "primary"} onClick={() => go("composer", "add")}>
          Add a robot
        </Button>
      </SectionHead>
      {open.map((run) => (
        <OpenRun key={run.run_id} now={now} run={run} />
      ))}
      {robots?.length === 0 && open.length === 0 && (
        <Empty title="No robot yet">Add a robot to start. You need its code, its body file and its settings.</Empty>
      )}
      <ul className="grid gap-4 lg:grid-cols-2">
        {(robots ?? []).map((record) => (
          <RobotRow key={record.robot_id} now={now} record={record} />
        ))}
      </ul>
      {over.length > 0 && (
        <Fold count={over.length} title="Earlier runs">
          <ul className="space-y-1 text-[14px]">
            {over.map((run) => (
              <li key={run.run_id}>
                <a className={LINK} href={href("composer", "run", run.run_id)}>
                  Run {run.run_id}
                </a>{" "}
                <span className="text-muted">
                  {run.robot_id}, {label("onboarding:run_state", run.state).toLowerCase()} {ago(run.changed_at, now)}
                </span>
              </li>
            ))}
          </ul>
        </Fold>
      )}
    </div>
  );
}
