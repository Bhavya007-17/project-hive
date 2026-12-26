// One robot: where it stands, what changed, what is missing, its description, and who approved it.
import { getGaps, listApprovals } from "../api/composer.js";
import { useRobots } from "../api/hooks.js";
import { usePackage } from "../api/packages.js";
import { useRequest } from "../api/useRequest.js";
import { means } from "../api/words.js";
import { go, href } from "../shell/route.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Fold } from "../ui/Fold.jsx";
import { Empty, SectionHead } from "../ui/Section.jsx";
import { ago } from "../ui/text.js";
import { DriftCard } from "./DriftCard.jsx";
import { FactsPane } from "./FactsPane.jsx";
import { GapsPane } from "./GapsPane.jsx";
import { LimitsPane } from "./LimitsPane.jsx";
import { RemotePane } from "./RemotePane.jsx";
import { Paused, RobotState, useDrift } from "./RobotList.jsx";
import { SkillsPane } from "./SkillsPane.jsx";
import { StreamsPane } from "./StreamsPane.jsx";
import { dateTime, shortHash } from "./reviewModel.js";

/* While the Composer is down its card on top says so. An error is only worth words when the Composer refused. */
const Refused = ({ error }) => (error && error.kind !== "down" ? <ActionError error={error} /> : null);

/** Words for a list that is not there: unknown is not the same as empty. */
function Missing({ what, request }) {
  return (
    <>
      <p className="text-muted">{request.loading ? `Loading the ${what}.` : `The ${what} are not loaded.`}</p>
      <Refused error={request.error} />
    </>
  );
}

function Approvals({ list }) {
  if (list.length === 0) return <Empty title="No approval yet" />;
  return (
    <ul className="rounded-2xl border border-line bg-card px-4 py-1 text-[14px]">
      {[...list]
        .sort((a, b) => b.at - a.at)
        .map(({ kind, run_id, version, by, at, bundle_hash, package_hash }) => (
          <li className="border-t border-line py-3 first:border-t-0" key={`${run_id}-${kind}-${version}-${at}`}>
            <p>
              {by} approved version {version} on {dateTime(at)}
            </p>
            <p className="text-muted">{means("onboarding:approval_kind", kind)}</p>
            <p className="text-[13px] text-faint">
              {package_hash ? "Package" : "Bundle"} <span className="font-mono">{shortHash(package_hash ?? bundle_hash)}</span>
            </p>
          </li>
        ))}
    </ul>
  );
}

function Description({ robotId, version }) {
  const { data: pkg, error, loading } = usePackage(robotId, version);
  if (!pkg) {
    if (error) return <Refused error={error} />;
    return <p className="text-muted">{loading ? "Loading the description of the robot." : "The Composer has no description for this version."}</p>;
  }
  return (
    <div className="space-y-4">
      <Fold count={pkg.facts.length} title="Facts">
        <FactsPane pkg={pkg} />
      </Fold>
      <Fold count={pkg.limits.length} title="Limits">
        <LimitsPane pkg={pkg} />
      </Fold>
      <Fold count={pkg.skills.length} title="Skills">
        <SkillsPane pkg={pkg} />
      </Fold>
      <Fold count={pkg.streams.length} title="Streams">
        <StreamsPane pkg={pkg} />
      </Fold>
      <Fold count={pkg.remote_control.controls.length} title="Remote control">
        <RemotePane pkg={pkg} />
      </Fold>
    </div>
  );
}

function Body({ record, now }) {
  const { conn } = useRobots();
  const down = conn.up === false;
  const { robot_id, state, version, package_hash, changed_at, paused, no_commands, run_id } = record;
  const drift = useDrift(record);
  const gaps = useRequest(
    async (options) => (version === undefined ? null : getGaps(robot_id, options)),
    [robot_id, version, package_hash, down],
  );
  const approvals = useRequest((options) => listApprovals(options), [robot_id, changed_at, state, run_id, down]);

  return (
    <div className="space-y-5">
      <SectionHead title={robot_id}>
        {/* The card of the change below has the same button. */}
        {!drift.data && <Button onClick={() => go("composer", "add", robot_id)}>Add again</Button>}
      </SectionHead>
      <section aria-label="State">
        <RobotState record={record} />
        <p className="mt-2 text-[14px] text-muted">{means("onboarding:robot_state", state)}</p>
        <p className="mt-1 text-[14px]">
          {version === undefined ? "This robot has no approved version." : `Version ${version}, package ${shortHash(package_hash)}`}
          <span className="text-faint">, changed {ago(changed_at, now)}</span>
        </p>
        {no_commands && <p className="mt-1 text-[14px] text-warn">Hive only reads it: {no_commands}</p>}
        <Paused paused={paused} />
        {run_id && (
          <p className="mt-2">
            <a className="font-semibold underline underline-offset-4" href={href("composer", "run", run_id)}>
              Open its run {run_id}
            </a>
          </p>
        )}
      </section>
      <DriftCard drift={drift.data} />
      <Refused error={drift.error} />
      {version !== undefined && (
        <>
          <Fold count={gaps.data?.gaps.length} open title="Open gaps">
            {gaps.data && gaps.data.version !== version && (
              <p className="mb-2 text-[14px] text-warn">These are the gaps of version {gaps.data.version}.</p>
            )}
            {gaps.data ? <GapsPane gaps={gaps.data.gaps} /> : <Missing request={gaps} what="gaps" />}
          </Fold>
          <Description robotId={robot_id} version={version} />
        </>
      )}
      <Fold open title="Approvals">
        {approvals.data ? (
          <Approvals list={approvals.data.filter((entry) => entry.robot_id === robot_id)} />
        ) : (
          <Missing request={approvals} what="approvals" />
        )}
      </Fold>
    </div>
  );
}

export function RobotDetail({ robotId, now }) {
  const { robots, conn } = useRobots();
  const record = robots?.find((robot) => robot.robot_id === robotId);
  if (record) return <Body now={now} record={record} />;
  if (!robots) return conn.up === false ? null : <p className="text-muted">Loading {robotId}.</p>;
  return (
    <Empty title={`There is no robot ${robotId}`}>
      <a className="underline underline-offset-4" href={href("composer")}>
        See all robots
      </a>
    </Empty>
  );
}
