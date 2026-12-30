// The reviewed version beside the calibrated one: what was measured, which limits got stricter, which skills are gone.
import { getDrift, getFile, getTestPlan } from "../api/composer.js";
import { useRobots, useRuns } from "../api/hooks.js";
import { useRequest } from "../api/useRequest.js";
import { label, means } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Fold } from "../ui/Fold.jsx";
import { Spinner } from "../ui/icons.jsx";
import { Card, SectionHead } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { limitChanges, limitText, newestCalibration, partnersOf, plainName, triesOf, valueBefore, valueText } from "./calibrateModel.js";
import { FinalApproval } from "./FinalApproval.jsx";
import { Measured, ResultCard } from "./ResultCard.jsx";

async function loadRobot(run, robotId, afterVersion, options) {
  // A version of a run that ended before its tests has a package and no calibration. The search must not end there.
  const load = async (version) =>
    (await getFile(robotId, version, "calibration.json", options)) ?? getFile(robotId, version, "package.json", options);
  const calibration = await newestCalibration(load, run.run_id, afterVersion);
  if (!calibration) throw new Error(`The Composer has no calibrated version of ${robotId} for this run yet.`);
  const { version, reviewed_version } = calibration;
  const [before, after] = await Promise.all([
    getFile(robotId, reviewed_version, "package.json", options),
    getFile(robotId, version, "package.json", options),
  ]);
  const gone = !before ? reviewed_version : !after ? version : null;
  if (gone !== null) throw new Error(`The Composer has no package for version ${gone} of ${robotId}.`);
  return { robotId, calibration, before, after };
}

async function loadAll(run, robots, options) {
  const [plan, drift] = await Promise.all([getTestPlan(run.run_id, options), getDrift(run.robot_id, options)]);
  const live = (id) => robots?.find((robot) => robot.robot_id === id)?.version ?? 0;
  const bodies = await Promise.all([
    loadRobot(run, run.robot_id, plan.version, options),
    ...partnersOf(plan, run).map((id) => loadRobot(run, id, live(id), options)),
  ]);
  return { runId: run.run_id, plan, drift, bodies };
}

const HEAD = "py-1 pr-4 text-left text-[13px] font-medium text-muted";
const CELL = "py-2 pr-4 align-top";

function Limits({ before, calibration }) {
  const changes = limitChanges(before, calibration);
  const changed = new Set(changes.map((change) => change.limit_id));
  const same = before.limits.filter((limit) => !changed.has(limit.id));
  return (
    <Card title="Limits">
      {changes.length === 0 ? (
        <p className="text-[15px] text-muted">No limit changed.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-[15px]">
            <thead>
              <tr>
                {["Limit", "Reviewed", "Calibrated", "Why"].map((head) => (
                  <th className={HEAD} key={head} scope="col">
                    {head}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {changes.map((change) => (
                <tr className="border-t border-line" key={change.limit_id}>
                  <td className={CELL}>{plainName(change.limit_id)}</td>
                  <td className={CELL}>{valueText(change.old, change.unit)}</td>
                  <td className={`${CELL} font-medium`}>{valueText(change.new, change.unit)}</td>
                  <td className={`${CELL} text-[14px] text-muted`}>{means("onboarding:limit_rule", change.rule)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {same.length > 0 && (
        <div className="mt-3">
          <Fold count={same.length} title="Limits that stay the same">
            <ul className="space-y-1 text-[14px]">
              {same.map((limit) => (
                <li key={limit.id}>
                  {plainName(limit.id)}: {limitText(limit)}
                </li>
              ))}
            </ul>
          </Fold>
        </div>
      )}
    </Card>
  );
}

function Skills({ title, none, children, count }) {
  return (
    <Card title={title}>{count > 0 ? <ul className="space-y-1.5 text-[15px]">{children}</ul> : <p className="text-[15px] text-muted">{none}</p>}</Card>
  );
}

function Compared({ robotId, calibration, before }) {
  const { version, reviewed_version, measurements, taken_away, pending } = calibration;
  return (
    <section aria-label={robotId} className="space-y-4">
      <h3 className="text-[18px] font-semibold">
        {robotId}: version {version}, compared with version {reviewed_version}
      </h3>
      <Limits before={before} calibration={calibration} />
      <Card title="Measured values">
        {measurements.length === 0 ? (
          <p className="text-[15px] text-muted">Nothing was measured.</p>
        ) : (
          <ul aria-label="Measured values">
            {measurements.map((value) => (
              <Measured before={valueBefore(before, value.about)} key={value.about} value={value} />
            ))}
          </ul>
        )}
      </Card>
      <div className="grid gap-4 md:grid-cols-2">
        <Skills count={taken_away.length} none="No skill was taken away." title="Skills taken away">
          {taken_away.map(({ skill, test_id }) => (
            <li key={skill}>
              {label("package:skill", skill)}: the test {plainName(test_id)} failed.
            </li>
          ))}
        </Skills>
        <Skills count={pending.length} none="Every other skill has passed its test." title="Skills that still wait for a test">
          {pending.map(({ skill, test_id, waits_for }) => (
            <li key={skill}>
              {label("package:skill", skill)}: needs the test {plainName(test_id)}
              {waits_for && `, which waits for ${waits_for}`}. The Executive does not plan it.
            </li>
          ))}
        </Skills>
      </div>
    </section>
  );
}

function Drift({ drift }) {
  return (
    <Card title={`Changed since version ${drift.version} was approved`} tone="warn">
      <ul className="space-y-2 text-[14px]">
        {drift.changes.map(({ kind, what, difference, approved, now }, i) => (
          <li key={i}>
            <p className="break-words text-[15px]">{what}</p>
            <p className="text-muted">{means("onboarding:drift_kind", kind)}</p>
            {difference && <p className="text-muted">{means("onboarding:graph_difference", difference)}</p>}
            <p className="break-all">Approved: {approved}</p>
            <p className="break-all">Now: {now}</p>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function ComparePage({ run }) {
  const { results, conn } = useRuns();
  const { robots } = useRobots();
  const down = conn.up === false;
  const versionsNow = robots?.map((robot) => `${robot.robot_id}@${robot.version}`).join(" ");
  const loaded = useRequest((options) => loadAll(run, robots, options), [run.run_id, run.changed_at, versionsNow, down]);
  const data = loaded.data?.runId === run.run_id ? loaded.data : null;
  const own = results[run.run_id] ?? [];

  return (
    <div className="space-y-5">
      <SectionHead title={`Compare ${run.robot_id} with its reviewed version`} />
      {down && <ServiceDown service="composer" since={conn.since} />}
      {!data && !loaded.error && !down && (
        <p className="flex items-center gap-2 text-[15px] text-muted" role="status">
          <Spinner size={16} /> Loading both versions.
        </p>
      )}
      {loaded.error && !down && (
        <div className="space-y-3">
          <ActionError error={loaded.error} />
          <Button onClick={loaded.reload}>Load again</Button>
        </div>
      )}
      {data && (
        <div className={`space-y-6 ${down ? "opacity-60" : ""}`}>
          {data.drift && <Drift drift={data.drift} />}
          {data.bodies.map((body) => (
            <Compared key={body.robotId} {...body} />
          ))}
          {own.length > 0 && (
            <Fold title="Test results">
              <div className="space-y-3">
                {data.plan.tests
                  .map((test) => [test, triesOf(own, test.test_id)[0]])
                  .filter(([, result]) => result)
                  .map(([test, result]) => (
                    <ResultCard key={test.test_id} result={result} skills={test.skills} />
                  ))}
              </div>
            </Fold>
          )}
          <FinalApproval
            disabled={down || loaded.loading || loaded.error !== null}
            onStale={loaded.reload}
            run={run}
            versions={data.bodies.map(({ robotId, after }) => ({ robot_id: robotId, version: after.version, package_hash: after.package_hash }))}
          />
        </div>
      )}
    </div>
  );
}
