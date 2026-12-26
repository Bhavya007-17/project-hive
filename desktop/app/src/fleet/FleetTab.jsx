// The Fleet tab: one card for each approved robot, or the page of one robot.
import { GATEWAYS } from "../api/gateway.js";
import { useFleet, useMission, useRobots } from "../api/hooks.js";
import { useName } from "../api/session.js";
import { useNow } from "../api/time.js";
import { href } from "../shell/route.js";
import { Empty } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { fleetLine, isStale, questionsByRobot } from "./fleetModel.js";
import { RobotCard } from "./RobotCard.jsx";
import { LastHeard, RobotPage } from "./RobotPage.jsx";
import { StopRobotButton } from "./StopRobotButton.jsx";

const GRID = "grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(min(360px,100%),1fr))]";
const GLOW = { background: "radial-gradient(ellipse 60% 120% at 92% 0%, rgb(217 119 87 / 0.16), transparent 70%)" };

function Waiting() {
  return (
    <div className={GRID} role="status">
      <span className="sr-only">Waiting for the fleet service</span>
      {GATEWAYS.map((id) => (
        <div aria-hidden="true" className="h-64 overflow-hidden rounded-2xl border border-line bg-card" key={id}>
          <div className="shimmer-bar h-0.5" />
        </div>
      ))}
    </div>
  );
}

function StopOnly() {
  return (
    <div>
      <p className="text-[15px]">STOP ALL and Stop this robot still work.</p>
      <ul className="mt-4 space-y-3">
        {GATEWAYS.map((id) => (
          <li className="flex items-center gap-4" key={id}>
            <span className="w-24 font-medium">{id}</span>
            <StopRobotButton robotId={id} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function Cards({ fleet, stale, now }) {
  const { robots: records, conn: composer } = useRobots();
  const { state: mission } = useMission();
  const name = useName();
  const questions = questionsByRobot(mission);
  if (fleet.robots.length === 0) {
    return (
      <Empty title="No robot is approved yet">
        <a className="underline hover:text-ink" href={href("composer")}>
          Add a robot in the Composer tab
        </a>
      </Empty>
    );
  }
  return (
    <>
      {composer.up === false && <ServiceDown service="composer" since={composer.since} />}
      <div className={GRID}>
        {fleet.robots.map((status) => (
          <RobotCard
            key={status.robot_id}
            name={name}
            now={now}
            record={records?.find((record) => record.robot_id === status.robot_id)}
            stale={stale}
            status={status}
            waiting={questions[status.robot_id]}
          />
        ))}
      </div>
    </>
  );
}

function Overview() {
  const { status: fleet, conn } = useFleet();
  const now = useNow();
  const stale = isStale(fleet, conn, now);
  const down = conn.up === false;
  return (
    <div>
      <header className="px-4 pb-6 pt-10 sm:px-8" style={GLOW}>
        <h1 className="font-display text-[clamp(36px,4vw,56px)] leading-[1.05] tracking-display">Your fleet</h1>
        {fleet?.robots.length > 0 && <p className="mt-2 text-[15px] text-muted">{fleetLine(fleet.robots)}</p>}
      </header>
      <section aria-label="Robots" className="space-y-4 px-4 pb-10 sm:px-8">
        {down && <ServiceDown service="fleet" since={conn.since} />}
        {fleet && stale && <LastHeard fleet={fleet} now={now} />}
        {fleet && <Cards fleet={fleet} now={now} stale={stale} />}
        {!fleet && (down ? <StopOnly /> : <Waiting />)}
      </section>
    </div>
  );
}

export default function FleetTab({ robotId }) {
  return robotId ? <RobotPage key={robotId} robotId={robotId} /> : <Overview />;
}
