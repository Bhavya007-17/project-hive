// The mission is suspended: why, what must happen first, which robots are not ready, and Resume or End.
import { useState } from "react";
import { endMission, resumeMission } from "../api/exec.js";
import { useAction } from "../api/useAction.js";
import { label, word } from "../api/words.js";
import { href } from "../shell/route.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Dialog } from "../ui/Dialog.jsx";
import { Card } from "../ui/Section.jsx";
import { fleetIsOld, robotsToRearm, suspendCauses, unknownCount } from "./liveModel.js";

/** Asks once, then ends the mission. AskCard and LiveMission use it too. */
export function EndMissionButton({ disabled = false, kind = "secondary" }) {
  const [asking, setAsking] = useState(false);
  const { run, busy, error, clear } = useAction();
  function close() {
    clear();
    setAsking(false);
  }
  async function end() {
    if (await run(() => endMission())) setAsking(false);
  }
  return (
    <>
      <Button disabled={disabled} kind={kind} onClick={() => setAsking(true)}>
        End the mission
      </Button>
      {asking && (
        <Dialog
          actions={
            <>
              <Button disabled={busy} kind="quiet" onClick={close}>
                Back
              </Button>
              <Button busy={busy} disabled={disabled} kind="danger" onClick={end}>
                Yes, end it
              </Button>
            </>
          }
          title="End the mission?"
          tone="danger"
        >
          <p>This ends the mission. Robots stop where they stand; a drone lands.</p>
          <div className="mt-3">
            <ActionError error={error} />
          </div>
        </Dialog>
      )}
    </>
  );
}

function Cause({ cause, robots }) {
  const entry = word("executive:suspend_cause", cause);
  return (
    <li>
      <p className="text-[15px]">
        {robots.length > 0 && <span className="font-medium">{robots.join(", ")}: </span>}
        {entry.means}
      </p>
      <p className="text-[14px] text-muted">Before you resume: {entry.before_resume ?? "not reported"}</p>
    </li>
  );
}

function RobotLine({ robotId, stop, mode }) {
  const latched = stop !== "none";
  return (
    <li className="flex flex-wrap items-baseline gap-x-3">
      <span className="font-medium">{robotId}</span>
      <span className="text-warn">
        {latched ? `Stop: ${label("gateway:stop_state", stop)}` : `Mode: ${label("gateway:control_mode", mode)}`}
      </span>
      <a className="font-medium text-coral underline-offset-4 hover:underline" href={href("fleet", robotId)}>
        {latched ? `Re-arm ${robotId}` : `Hand ${robotId} back`} in the Fleet tab
      </a>
    </li>
  );
}

export function RobotsNotReady({ robots }) {
  return (
    <ul aria-label="Robots that are not ready" className="mt-3 space-y-1 text-[14px]">
      {robots.map((robot) => (
        <RobotLine key={robot.robotId} {...robot} />
      ))}
    </ul>
  );
}

const plural = (n) => (n === 1 ? "1 task has" : `${n} tasks have`);

export function SuspendedCard({ mission, plan, fleet, log, now, disabled = false }) {
  const { run, busy, error } = useAction();
  const waiting = robotsToRearm(plan, mission.tasks, fleet, log);
  const causes = suspendCauses(mission, log, waiting);
  const old = fleetIsOld(fleet, now);
  const unknown = unknownCount(mission.tasks);

  let reason;
  if (old) reason = "The fleet service does not answer, so the app cannot see whether the robots are ready.";
  else if (waiting.length > 0) reason = "Not every robot is ready.";

  return (
    <Card title="The mission is suspended" tone="warn">
      {causes.some(({ cause }) => cause === "executive_restart") && (
        <p className="mb-2 text-[15px] font-medium">The Executive restarted. The mission is suspended.</p>
      )}
      <ul className="space-y-2">
        {causes.map((entry) => (
          <Cause key={entry.cause} {...entry} />
        ))}
      </ul>
      {unknown > 0 && <p className="mt-2 text-[14px] text-warn">{plural(unknown)} an unknown result.</p>}
      {!old && waiting.length > 0 && <RobotsNotReady robots={waiting} />}
      <p className="mt-3 text-[14px] text-muted">After Resume, Hive looks again, plans again and asks for your approval.</p>
      <div className="mt-4 flex flex-wrap items-start gap-3">
        <Button busy={busy} disabled={disabled || Boolean(reason)} kind="primary" onClick={() => run(resumeMission)} reason={reason}>
          {mission.suspend_cause === "person_step" ? "Try again" : "Resume"}
        </Button>
        <EndMissionButton disabled={disabled} />
      </div>
      {error && (
        <div className="mt-3">
          <ActionError error={error} />
        </div>
      )}
    </Card>
  );
}
