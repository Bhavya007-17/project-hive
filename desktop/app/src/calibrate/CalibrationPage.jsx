// The calibration of one robot: the work list on the left, the test at hand on the right, and what the run waits for on top.
import { useState } from "react";
import { getTestPlan, sendRunCommand } from "../api/composer.js";
import { useFleet, useRuns } from "../api/hooks.js";
import { useName } from "../api/session.js";
import { useAction } from "../api/useAction.js";
import { useRequest } from "../api/useRequest.js";
import { label, means } from "../api/words.js";
import { href } from "../shell/route.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Spinner } from "../ui/icons.jsx";
import { Card, SectionHead } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { plainName, testState } from "./calibrateModel.js";
import { TestCard } from "./TestCard.jsx";
import { TestList } from "./TestList.jsx";

/* These two have their button on the card of the test. */
const ON_THE_CARD = new Set(["start_button", "person_step"]);

function FleetLink({ robotId }) {
  return (
    <a className="font-medium text-coral underline underline-offset-4" href={href("fleet", robotId)}>
      Re-arm {robotId} on the Fleet tab
    </a>
  );
}

function Suspended({ run, robotId, down }) {
  const { run: act, busy, error } = useAction();
  return (
    <Card title="The calibration is suspended" tone="warn">
      <p className="text-[15px]">{run.says ?? means("onboarding:run_state", "suspended")}</p>
      <p className="mt-1 text-[15px]">
        A stopped robot must be re-armed first. <FleetLink robotId={robotId} />
      </p>
      <div className="mt-4 space-y-3">
        <Button busy={busy} disabled={down} kind="primary" onClick={() => act(() => sendRunCommand(run.run_id, "resume"))}>
          Go on
        </Button>
        {error && <ActionError error={error} />}
      </div>
    </Card>
  );
}

function Notice({ run, robotId, down }) {
  const { state, waits_for: reason, says } = run;
  if (state === "suspended") return <Suspended down={down} robotId={robotId} run={run} />;
  if (reason && !ON_THE_CARD.has(reason)) {
    const lease = reason === "motion_lease";
    return (
      <Card title={lease ? "Waiting for the right to move" : label("onboarding:wait_reason", reason)} tone="warn">
        <p className="text-[15px]">
          {lease ? "A mission has the right to move. The test starts when it is free." : means("onboarding:wait_reason", reason)}
        </p>
        {says && <p className="mt-1 text-[15px]">{says}</p>}
        {reason === "rearm" && (
          <p className="mt-2 text-[15px]">
            <FleetLink robotId={robotId} />
          </p>
        )}
      </Card>
    );
  }
  if (state === "calibrating") return says ? <p className="text-[15px]">{says}</p> : null;
  return (
    <Card title={label("onboarding:run_state", state)}>
      <p className="text-[15px]">{says ?? means("onboarding:run_state", state)}</p>
    </Card>
  );
}

function shownTest(plan, run, picked) {
  const nowId = run.now?.test_id;
  // A pick holds only until the run moves to another test, so nobody misses the test that waits.
  const byHand = picked && picked.during === nowId ? plan.tests.find((test) => test.test_id === picked.testId) : undefined;
  return byHand ?? plan.tests.find((test) => test.test_id === nowId) ?? plan.tests.find((test) => testState(test, run) === "open") ?? plan.tests[0];
}

export function CalibrationPage({ run }) {
  const { results: allResults, conn } = useRuns();
  const { status: fleet } = useFleet();
  const name = useName();
  const [picked, setPicked] = useState(null);
  const down = conn.up === false;
  const loaded = useRequest((options) => getTestPlan(run.run_id, options), [run.run_id, run.plan_hash, down]);

  const plan = loaded.data?.run_id === run.run_id ? loaded.data : null;
  const results = allResults[run.run_id] ?? [];
  const nowId = run.now?.test_id;
  const test = plan ? shownTest(plan, run, picked) : null;
  const nowTest = plan?.tests.find((other) => other.test_id === nowId);
  const choose = (testId) => setPicked({ testId, during: nowId });

  return (
    <div className="space-y-5">
      <SectionHead title={`Calibrate ${run.robot_id}`} />
      {down && (
        <div className="space-y-2">
          <ServiceDown service="composer" since={conn.since} />
          <p className="text-[14px] text-muted">The robot holds. The gateway stops a held button by itself.</p>
        </div>
      )}
      <Notice down={down} robotId={nowTest?.robot_id ?? run.robot_id} run={run} />
      {!plan && !loaded.error && !down && (
        <p className="flex items-center gap-2 text-[15px] text-muted" role="status">
          <Spinner size={16} /> Loading the test plan.
        </p>
      )}
      {!plan && loaded.error && !down && (
        <div className="space-y-3">
          <ActionError error={loaded.error} />
          <Button onClick={loaded.reload}>Load again</Button>
        </div>
      )}
      {plan && (
        <div className="grid items-start gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
          <div className={`max-lg:order-2 ${down ? "opacity-60" : ""}`}>
            <TestList chosen={test.test_id} onChoose={choose} plan={plan} results={results} run={run} />
          </div>
          <div className="space-y-4">
            {nowTest && nowTest !== test && (
              <Button onClick={() => setPicked(null)}>Back to the test at hand: {plainName(nowId)}</Button>
            )}
            <TestCard
              down={down}
              key={test.test_id}
              name={name}
              results={results}
              run={run}
              status={fleet?.robots.find((robot) => robot.robot_id === test.robot_id) ?? null}
              test={test}
            />
          </div>
        </div>
      )}
    </div>
  );
}
