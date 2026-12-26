// The rail beside the mission: the small map, one line for each robot, who holds the rights, and the repairs that are left.
import { label, margin, means } from "../api/words.js";
import { MiniMap } from "../map/MiniMap.jsx";
import { href } from "../shell/route.js";
import { TONE_TEXT } from "../ui/Chip.jsx";
import { SimTag } from "../ui/SimTag.jsx";
import { ago, duration } from "../ui/text.js";
import { fleetIsOld } from "./liveModel.js";

const LINK_TONE = { ok: "live", back: "warn", amber: "warn", lost: "danger" };
const STOP_TONE = { confirmed: "danger", holding: "danger", stopping: "danger", not_held: "danger" };
const RIGHT = { motion: "the right to move", mule_deck: "the mule's deck" };

function thinkingTone(seconds) {
  if (typeof seconds !== "number") return "warn";
  if (seconds > margin("M-quiet").start) return "danger";
  return seconds > margin("M-slow").start ? "warn" : "muted";
}

const secondsWords = (field) => (typeof field.value === "number" ? duration(field.value) : "for an unknown time");

const Old = ({ at, now }) => <p className="text-[13px] text-warn">Old values, last heard {ago(at, now)}.</p>;

/* fleetOld: the whole status is old, and the line above the list says so. One robot can also be silent alone. */
function RobotLine({ robot, fleetOld, now }) {
  const { robot_id, stop, mode, link, clock, thinking_s, hover_left_s } = robot;
  const heard = Math.min(stop.seen_at, mode.seen_at, link.seen_at);
  const old = now - heard > margin("M-age-telemetry").start;
  const latched = stop.value !== "none";
  const state = latched
    ? { words: `Stop: ${label("gateway:stop_state", stop.value).toLowerCase()}`, tone: STOP_TONE[stop.value] ?? "warn" }
    : { words: `Mode: ${label("gateway:control_mode", mode.value).toLowerCase()}`, tone: mode.value === "unknown" ? "warn" : "muted" };
  return (
    <li className={`py-2 text-[14px] ${fleetOld || old ? "opacity-60" : ""}`} data-testid={`rail-${robot_id}`}>
      <p className="flex items-center gap-2">
        <a className="font-medium text-ink underline-offset-4 hover:underline" href={href("fleet", robot_id)}>
          {robot_id}
        </a>
        {clock.value === "sim" && <SimTag />}
      </p>
      {old && !fleetOld && <Old at={heard} now={now} />}
      <p className="flex flex-wrap gap-x-3">
        <span className={TONE_TEXT[state.tone]}>{state.words}</span>
        <span className={TONE_TEXT[LINK_TONE[link.value] ?? "warn"]}>Link: {label("gateway:link_state", link.value).toLowerCase()}</span>
      </p>
      {thinking_s && <p className={TONE_TEXT[thinkingTone(thinking_s.value)]}>Thinking {secondsWords(thinking_s)}</p>}
      {hover_left_s && (
        <p className="text-muted">
          {typeof hover_left_s.value === "number" ? `Can hover for ${duration(hover_left_s.value)} more` : "Hover time left: unknown"}
        </p>
      )}
    </li>
  );
}

function Block({ title, children }) {
  return (
    <section className="mt-6">
      <h3 className="mb-1 text-[14px] font-semibold">{title}</h3>
      {children}
    </section>
  );
}

const Quiet = ({ children }) => <p className="text-[14px] text-muted">{children}</p>;

export function RightRail({ mission, fleet, now }) {
  const grants = mission?.grants ?? [];
  const budgets = mission?.budgets_left ?? [];
  const old = fleetIsOld(fleet, now);
  return (
    <aside aria-label="Robots and rights" className="border-line bg-sidebar px-5 py-6 lg:border-l">
      <MiniMap height={220} />
      <Block title="Robots">
        {!fleet && <Quiet>The fleet service has not answered yet.</Quiet>}
        {fleet && old && <Old at={fleet.sent_at} now={now} />}
        {fleet?.robots.length === 0 && <Quiet>No robot is approved yet. Add one in the Composer tab.</Quiet>}
        <ul className="divide-y divide-line">
          {fleet?.robots.map((robot) => (
            <RobotLine fleetOld={old} key={robot.robot_id} now={now} robot={robot} />
          ))}
        </ul>
      </Block>
      {mission?.mission_id && (
        <Block title="Who holds the rights">
          {grants.length === 0 && <Quiet>Nobody.</Quiet>}
          {grants.map((grant) => (
            <p className="text-[14px]" key={grant.grant_id} title={means("executive:shared_resource", grant.resource)}>
              {grant.robot_id} has {RIGHT[grant.resource] ?? label("executive:shared_resource", grant.resource)}.
            </p>
          ))}
        </Block>
      )}
      {budgets.length > 0 && (
        <Block title="Repairs left without asking">
          {budgets.map((entry) => (
            <p className="flex justify-between gap-3 text-[14px] text-muted" key={entry.margin}>
              {margin(entry.margin).means}
              <span className="font-mono text-ink">{entry.left}</span>
            </p>
          ))}
        </Block>
      )}
    </aside>
  );
}
