// The page of one robot: its values, driving by hand, the drone's safety settings, its topics and what was refused.
import { GATEWAYS } from "../api/gateway.js";
import { useFleet, useMission, useRobots, useRobotStatus } from "../api/hooks.js";
import { usePackage } from "../api/packages.js";
import { useName } from "../api/session.js";
import { useNow } from "../api/time.js";
import { useChannels } from "../api/world.js";
import { ManualPanel } from "../manual/ManualPanel.jsx";
import { href } from "../shell/route.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Card, Empty } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { ago } from "../ui/text.js";
import { FlightSettings } from "./FlightSettings.jsx";
import { isStale, questionsByRobot } from "./fleetModel.js";
import { RearmButton } from "./RearmDialog.jsx";
import { RefusedList } from "./RefusedList.jsx";
import { RecordNotes, RobotState } from "./RobotCard.jsx";
import { RobotValues } from "./RobotValues.jsx";
import { StopRobotButton } from "./StopRobotButton.jsx";
import { TopicList } from "./TopicList.jsx";

export function LastHeard({ fleet, now }) {
  return (
    <p className="text-[14px] text-warn" role="status">
      The values are old. Last heard {ago(fleet.sent_at, now)}.
    </p>
  );
}

function Topics({ robotId }) {
  const { data, error, loading } = usePackage(robotId);
  const { conn } = useRobots();
  const channels = useChannels();
  if (!data && loading) return <p className="text-[14px] text-muted">Loading the topics of this robot.</p>;
  if (error && error.kind !== "down") return <ActionError error={error} />;
  if (!data && !error && conn.up !== false) return <Empty title="No topics yet">The Composer has no package of this robot.</Empty>;
  return (
    <>
      {/* The list names a silent Composer itself when it has no package. */}
      {data && conn.up === false && <ServiceDown service="composer" since={conn.since} />}
      <TopicList channels={channels} pkg={data} />
    </>
  );
}

function Head({ robotId, children }) {
  return (
    <header className="space-y-3">
      <a className="text-[14px] text-muted hover:text-ink hover:underline" href={href("fleet")}>
        All robots
      </a>
      <h1 className="font-display text-[clamp(30px,4vw,44px)] leading-tight tracking-display">{robotId}</h1>
      {children}
    </header>
  );
}

export function RobotPage({ robotId }) {
  const { status: fleet, conn } = useFleet();
  const status = useRobotStatus(robotId);
  const { robots } = useRobots();
  const { state: mission } = useMission();
  const name = useName();
  const now = useNow();
  const stale = isStale(fleet, conn, now);
  const record = robots?.find((robot) => robot.robot_id === robotId);

  if (fleet && !status) {
    return (
      <div className="mx-auto max-w-[1100px] space-y-6 px-4 py-8 sm:px-8">
        <Head robotId={robotId} />
        <Empty title="This robot is not in the fleet">Add and approve it in the Composer tab first.</Empty>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-[1100px] space-y-6 px-4 py-8 sm:px-8">
      <Head robotId={robotId}>
        {status && <RobotState stale={stale} status={status} waiting={questionsByRobot(mission)[robotId]} />}
        {fleet && stale && <LastHeard fleet={fleet} now={now} />}
        <div className="flex flex-wrap items-start gap-2">
          {(status || GATEWAYS.includes(robotId)) && <StopRobotButton robotId={robotId} />}
          {status && <RearmButton name={name} stale={stale} status={status} />}
          <a className="btn btn-secondary" href={href("composer", "robot", robotId)}>
            Open in the Composer tab
          </a>
        </div>
      </Head>
      <Card title="Values">
        {status ? <RobotValues all now={now} status={status} /> : <p className="text-[14px] text-muted">No value has arrived yet.</p>}
        <div className="mt-4 space-y-2">
          <RecordNotes record={record} />
        </div>
      </Card>
      <ManualPanel robotId={robotId} />
      {robotId === "drone-01" && <FlightSettings />}
      <Topics robotId={robotId} />
      <RefusedList robotId={robotId} />
    </div>
  );
}
