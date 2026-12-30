// The thread of the mission: what was said and decided, and below it the one thing that goes on now.
import { answerQuestion } from "../api/exec.js";
import { margin } from "../api/words.js";
import { ArenaCard } from "../live/ArenaCard.jsx";
import { LiveMission } from "../live/LiveMission.jsx";
import { answeredBy } from "../live/liveModel.js";
import { RepairNotice } from "../live/RepairNotice.jsx";
import { HiveMark } from "../ui/icons.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { clock } from "../ui/text.js";
import { HiveBubble, UserBubble } from "./Bubbles.jsx";
import { ClarificationCard } from "./ClarificationCard.jsx";
import { PlanCard } from "./PlanCard.jsx";
import { newestPlan, planningSince } from "./threadModel.js";

export const EXAMPLE_GOAL = "Bring the red box to home base.";
export const NOW_ID = "mission-now";
const BEFORE_RUNNING = new Set(["planning", "clarifying", "awaiting_approval"]);
const STILL_PLANNING_S = 60;

function Hero({ onExample, disabled }) {
  return (
    <div className="flex flex-col items-center px-2 pb-10 pt-[10vh] text-center">
      <HiveMark className="text-coral" size={40} />
      <h1 className="mt-5 font-display text-[clamp(30px,3.2vw,42px)] leading-tight tracking-display">What should the fleet do?</h1>
      <p className="mt-2 max-w-[52ch] text-[15px] leading-relaxed text-muted">
        Type a goal below. Hive makes a plan, and nothing moves until you approve it.
      </p>
      <button className="chip mt-6 disabled:opacity-45" disabled={disabled} onClick={() => onExample?.(EXAMPLE_GOAL)} type="button">
        {EXAMPLE_GOAL}
      </button>
      <p className="mt-10 text-[13px] text-faint">The list of earlier missions, with Replay, comes after the first demo.</p>
    </div>
  );
}

function Loading() {
  return (
    <div className="space-y-3" role="status">
      <p className="text-[15px] text-muted">Reading the mission state ...</p>
      <div aria-hidden="true" className="shimmer-bar h-0.5 w-full rounded-full" />
    </div>
  );
}

function Planning({ since, now }) {
  const long = since !== null && now - since > STILL_PLANNING_S;
  const quietMin = Math.round(margin("M-quiet").start / 60);
  return (
    <div className="rounded-2xl border border-line bg-card px-4 py-3" role="status">
      <p className="shimmer-text w-fit text-[15px] font-semibold">Hive is planning</p>
      {long && (
        <p className="mt-1 text-[14px] text-muted">
          Still planning. After {quietMin} minutes without an answer the mission is suspended.
        </p>
      )}
    </div>
  );
}

function answeredWords(event) {
  const who = answeredBy(event);
  if (!who) return "";
  return ` Answered by ${who === "model" ? "the model" : who}.`;
}

function Line({ at, children }) {
  return (
    <p className="flex gap-3 text-[14px] text-muted">
      <span className="flex-none font-mono text-[13px] leading-[21px] text-faint">{clock(at)}</span>
      <span className="min-w-0 break-words">{children}</span>
    </p>
  );
}

function Item({ item, mission, newest, now, fleet, down }) {
  switch (item.type) {
    case "goal":
    case "message":
      return <UserBubble at={item.at} name={item.name} words={item.words} />;
    case "question":
      return (
        <div className="space-y-2">
          <HiveBubble at={item.at} words={item.words} />
          {item.answer ? <UserBubble name={item.name} words={item.answer} /> : <p className="text-[14px] text-faint">No answer is in the log.</p>}
        </div>
      );
    case "plan": {
      const waiting = mission?.state === "awaiting_approval" && item.plan.plan_version === newest?.plan_version;
      return (
        <div id={waiting ? NOW_ID : undefined}>
          <PlanCard
            disabled={down}
            ends={item.ends}
            fleet={fleet}
            mission={mission}
            now={now}
            plan={item.plan}
            previous={item.previous}
            readOnly={!waiting}
            reason={item.reason}
            waiting={waiting}
          />
        </div>
      );
    }
    case "notice":
      return <RepairNotice event={item.event} now={now} />;
    case "arena":
      return <ArenaCard report={item.report} />;
    case "note":
      return (
        <Line at={item.at}>
          {item.words}
          {item.event.event === "answered" && answeredWords(item.event)}
        </Line>
      );
    default:
      return <Line at={item.at}>{item.words}</Line>;
  }
}

/** The card for what goes on now. A waiting plan stands in the thread itself, because it is its newest item. */
function Now({ mission, plans, log, now, fleet, down }) {
  const { state, question } = mission;
  if (state === "planning") return <Planning now={now} since={planningSince(log)} />;
  if (question) {
    return (
      <ClarificationCard disabled={down} key={question.question_id} onAnswer={(words) => answerQuestion(question, words)} question={question} />
    );
  }
  if (!state || BEFORE_RUNNING.has(state)) return null;
  return <LiveMission disabled={down} fleet={fleet} log={log} mission={mission} now={now} plans={plans} />;
}

/** items: threadItems() of the model. conn: the connection to the Executive. onExample(words) fills the goal box. */
export function Thread({ items, mission, plans, log, now, fleet, conn, onExample }) {
  const down = conn?.up === false;
  const shared = { mission, now, fleet, down };
  let content;
  if (!mission) content = down ? null : <Loading />;
  else if (!mission.mission_id) content = <Hero disabled={down} onExample={onExample} />;
  else {
    const newest = newestPlan({ mission, log, plans });
    content = (
      <div className={`space-y-5 ${down ? "opacity-60" : ""}`} data-mission={mission.mission_id}>
        {items.map((item) => (
          <Item item={item} key={item.key} newest={newest} {...shared} />
        ))}
        <div className="scroll-mt-4 empty:hidden" id={mission.state === "awaiting_approval" ? undefined : NOW_ID}>
          <Now {...shared} log={log} plans={plans} />
        </div>
      </div>
    );
  }
  return (
    <div className="mx-auto w-full max-w-[860px] space-y-5 px-4 pb-6 pt-8 sm:px-6">
      {down && <ServiceDown service="exec" since={conn.since} />}
      {content}
    </div>
  );
}
