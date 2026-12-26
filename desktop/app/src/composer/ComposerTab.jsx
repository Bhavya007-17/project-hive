// The Composer tab: picks the screen from the address and from the state of the run.
import { useState } from "react";
import { listApprovals, sendRunCommand } from "../api/composer.js";
import { useComposerFeed } from "../api/client.js";
import { useRobots, useRuns } from "../api/hooks.js";
import { useNow } from "../api/time.js";
import { useAction } from "../api/useAction.js";
import { useRequest } from "../api/useRequest.js";
import { label, means } from "../api/words.js";
import { CalibrationPage } from "../calibrate/CalibrationPage.jsx";
import { ComparePage } from "../calibrate/ComparePage.jsx";
import { go, href } from "../shell/route.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Chip } from "../ui/Chip.jsx";
import { Dialog } from "../ui/Dialog.jsx";
import { Card, Empty } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { ago } from "../ui/text.js";
import { AddRobot } from "./AddRobot.jsx";
import { ReviewPage } from "./ReviewPage.jsx";
import { RobotDetail } from "./RobotDetail.jsx";
import { RobotList } from "./RobotList.jsx";
import { SetupPicker } from "./SetupPicker.jsx";
import { isOver } from "./reviewModel.js";

const LINK = "font-medium underline decoration-line-strong underline-offset-4 hover:decoration-ink";
const TESTING = new Set(["ready", "calibrating", "suspended", "starting"]);

/** Which screen a run gets. "tests" in the address asks for the work list, once the run has one. */
function screenOf(run, wantsTests) {
  if (TESTING.has(run.state)) return "calibrate";
  if (wantsTests && run.tests) return "calibrate";
  if (run.state === "approving") return "compare";
  return run.state;
}

function CloseRun({ run, down }) {
  const { run: act, busy, error, clear } = useAction();
  const [asking, setAsking] = useState(false);
  const stay = () => {
    clear();
    setAsking(false);
  };
  return (
    <>
      <Button disabled={down} kind="quiet" onClick={() => setAsking(true)}>
        Close this run
      </Button>
      {asking && (
        <Dialog
          actions={
            <>
              <Button onClick={stay}>Keep it open</Button>
              <Button busy={busy} kind="danger" onClick={() => act(() => sendRunCommand(run.run_id, "close")).then((closed) => closed && stay())}>
                Close run {run.run_id}
              </Button>
            </>
          }
          onClose={stay}
          title={`Close the run of ${run.robot_id}?`}
        >
          <p className="mb-3 text-muted">This run ends without a live version. To try again, add the robot again.</p>
          <ActionError error={error} />
        </Dialog>
      )}
    </>
  );
}

function Working({ run }) {
  return (
    <Card title={label("onboarding:run_state", run.state)}>
      <p>{run.says ?? means("onboarding:run_state", run.state)}</p>
      <p className="mt-1 text-[14px] text-muted">You can leave this page. The robot list shows when it needs you.</p>
    </Card>
  );
}

function Done({ run, robots, down }) {
  const { data } = useRequest((options) => listApprovals(options), [run.run_id, down]);
  const version = data?.find((entry) => entry.run_id === run.run_id && entry.robot_id === run.robot_id && entry.kind === "final")?.version;
  const inUse = robots?.find((robot) => robot.robot_id === run.robot_id)?.version;
  const replaced = version !== undefined && inUse !== undefined && inUse !== version;
  const title = version === undefined ? means("onboarding:run_state", "done") : `${replaced ? "Went live" : "Live"} as version ${version}`;
  return (
    <Card title={title}>
      {replaced && <p className="mb-2 text-muted">Version {inUse} is in use now.</p>}
      <p className="flex flex-wrap gap-x-6 gap-y-2">
        <a className={LINK} href={href("composer", "robot", run.robot_id)}>
          See {run.robot_id}
        </a>
        <a className={LINK} href={href("composer", "run", run.run_id, "tests")}>
          See the test results
        </a>
      </p>
    </Card>
  );
}

function Ended({ run, down }) {
  const { run: act, busy, error, clear } = useAction();
  const failed = run.state === "failed";
  return (
    <Card title={failed ? "Reading failed" : "This run is closed"} tone={failed ? "danger" : undefined}>
      <p>{run.says ?? means("onboarding:run_state", run.state)}</p>
      <div className="mt-4 flex flex-wrap gap-3">
        {failed && (
          <Button busy={busy} disabled={down} kind="primary" onClick={() => act(() => sendRunCommand(run.run_id, "read_again"))}>
            Read again
          </Button>
        )}
        <Button onClick={() => go("composer", "add", run.robot_id)}>Add again</Button>
      </div>
      {error && (
        <div className="mt-3">
          <ActionError error={error} onClose={clear} />
        </div>
      )}
    </Card>
  );
}

const RUN_SCREENS = {
  intake: Working,
  reading: Working,
  picking_setup: SetupPicker,
  reviewing: ReviewPage,
  calibrate: CalibrationPage,
  compare: ComparePage,
  done: Done,
  failed: Ended,
  closed: Ended,
};

function RunFrame({ run, wantsTests, robots, conn, now }) {
  const name = screenOf(run, wantsTests);
  const Screen = RUN_SCREENS[name] ?? Working;
  const down = conn.up === false;
  const asked = wantsTests && !TESTING.has(run.state) && name === "calibrate";
  // The two pages of the calibration say themselves that the Composer is down.
  const saysItself = name === "calibrate" || name === "compare";
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 text-[14px]">
        <p className="flex flex-wrap items-center gap-3">
          <span className="font-semibold">Run {run.run_id}</span>
          <Chip title={means("onboarding:run_state", run.state)}>{label("onboarding:run_state", run.state)}</Chip>
          <span className="text-faint">changed {ago(run.changed_at, now)}</span>
          {run.state === "approving" && !wantsTests && (
            <a className={LINK} href={href("composer", "run", run.run_id, "tests")}>
              See the tests
            </a>
          )}
          {asked && (
            <a className={LINK} href={href("composer", "run", run.run_id)}>
              Back to the run
            </a>
          )}
        </p>
        {!isOver(run) && <CloseRun down={down} run={run} />}
      </div>
      {down && !saysItself && <ServiceDown service="composer" since={conn.since} />}
      <Screen down={down} robots={robots} run={run} />
    </div>
  );
}

function NotFound({ what }) {
  return (
    <Empty title={`There is no ${what}`}>
      <a className={LINK} href={href("composer")}>
        See all robots
      </a>
    </Empty>
  );
}

export default function ComposerTab({ parts = [] }) {
  useComposerFeed();
  const { robots } = useRobots();
  const { runs, conn } = useRuns();
  const now = useNow();
  const [view, id, more] = parts;
  const down = conn.up === false;
  // The answer to "Start reading" is a run that the polled list does not have yet.
  const [started, setStarted] = useState(null);
  const run = view === "run" ? [...(runs ?? []), started].find((entry) => entry?.run_id === id) : undefined;
  const openStarted = (fresh) => {
    setStarted(fresh);
    go("composer", "run", fresh.run_id);
  };

  let body;
  if (view === "add") {
    body = <AddRobot key={id ?? ""} onStarted={openStarted} robotId={id} />;
  } else if (view === "robot" && id) {
    body = <RobotDetail key={id} now={now} robotId={id} />;
  } else if (view === "run" && id) {
    if (run) body = <RunFrame conn={conn} key={id} now={now} robots={robots} run={run} wantsTests={more === "tests"} />;
    else if (runs) body = <NotFound what={`run ${id}`} />;
    else body = down ? null : <p className="text-muted">Loading run {id}.</p>;
  } else if (robots || runs) {
    body = <RobotList now={now} robots={robots} runs={runs} />;
  } else {
    body = down ? null : <p className="text-muted">Loading the robots.</p>;
  }

  return (
    <div className="mx-auto w-full max-w-[1180px] space-y-5 px-4 py-6 sm:px-6">
      {view && (
        <p className="text-[14px]">
          <a className={LINK} href={href("composer")}>
            All robots
          </a>
        </p>
      )}
      {down && !run && <ServiceDown service="composer" since={conn.since} />}
      {/* A run fades its own parts, so that its explanation stays readable. */}
      <div className={down && !run && view !== "add" ? "opacity-60" : ""}>{body}</div>
    </div>
  );
}
