// Turns the log of a mission into the items of the thread, and says why the goal box takes no words. Pure functions.
import { SERVICES } from "../api/request.js";
import { means } from "../api/words.js";

const NOTES = new Set([
  "answered",
  "suspended",
  "stop_seen",
  "rearm_seen",
  "handed_back",
  "resume_requested",
  "fresh_look",
  "model_checked",
  "executive_started",
  "ended",
]);
const DECISIONS = new Set(["plan_approved", "replan_approved"]);
const REASONS = new Set(["recovery", "operator_message", "resume_requested"]);
const STARTS_PLANNING = new Set([
  "mission_created",
  "question_answered",
  "operator_message",
  "plan_approved",
  "replan_approved",
  "resume_requested",
  "fresh_look",
]);
const ENDS_WORK = new Set(["dispatch_receipt", "agent_event", "proof", "person_step"]);
const RUNNING = new Set(["executing", "recovering", "fresh_look", "suspended"]);

const person = (event) => event.operator_name ?? event.message?.operator_name ?? null;
const approves = (event) => (event.message?.decision ?? "approve") === "approve";
const reasonOf = (event) => (event ? (event.message?.words ?? event.words) : null);

/** Every version the app knows, oldest first. The state can carry a plan whose log row has not come in yet, and the other way round. */
function versions({ mission, log = [], plans = [] }) {
  const logged = log.filter((event) => event.event === "plan_proposed" && event.message).map((event) => event.message);
  const all = new Map([...logged, ...plans].map((plan) => [plan.plan_version, plan]));
  if (mission?.plan) all.set(mission.plan.plan_version, mission.plan);
  return [...all.values()].sort((a, b) => a.plan_version - b.plan_version);
}

export const newestPlan = (source) => versions(source).at(-1) ?? null;

function questionItem(event, log) {
  const id = event.message?.question_id;
  const answers = log.filter((other) => other.event === "question_answered" && other.seq > event.seq);
  const answer = answers.find((other) => (id && other.message ? other.message.question_id === id : true));
  return {
    type: "question",
    words: event.message?.words ?? event.words,
    answer: answer ? (answer.message?.words ?? answer.words) : null,
    name: answer ? person(answer) : null,
  };
}

function decisionItem(event) {
  const name = person(event);
  if (!approves(event) || !name) return { type: "approved", words: event.words };
  if (name === "envelope") return { type: "approved", words: "Applied inside your approval." };
  return { type: "approved", words: `Approved by ${name}.` };
}

function itemOf(event, { mission, log }) {
  if (event.event === "mission_created" || event.event === "operator_message") {
    const type = event.event === "mission_created" ? "goal" : "message";
    return { type, words: event.message?.words ?? event.words, name: person(event) };
  }
  if (event.event === "question_asked") {
    const open = mission?.question && event.message?.question_id === mission.question.question_id;
    return open ? null : questionItem(event, log);
  }
  if (DECISIONS.has(event.event)) return decisionItem(event);
  if (event.event === "recovery" && event.words === mission?.ask?.words) return null; // the card of the open question shows it
  /* Without a reason nothing went wrong: Hive only asked how to go on. */
  if (event.event === "recovery" && event.reason) return { type: "notice", event };
  if (event.event === "arena_checked" && event.message) return { type: "arena", report: event.message };
  if (["arena_checked", "recovery"].includes(event.event) || NOTES.has(event.event)) return { type: "note", words: event.words, event };
  return null;
}

/**
 * items in time order: { key, type, at, ... } with type goal, message, question, plan, approved, notice, arena or note.
 * A plan item has { plan, previous, reason, ends }: ends is true when a rejection ends the mission, as before the first approval.
 */
export function threadItems({ mission, log = [], plans = [] }) {
  const items = [];
  const rows = [...log].sort((a, b) => a.seq - b.seq);
  const all = versions({ mission, log, plans });
  const placed = new Set();
  let reason = null;
  /* The app keeps only the last rows of a long mission. A mission that long has had an approval. */
  let approved = rows.length > 0 && rows[0].seq > 1;

  function addPlan(plan, at) {
    placed.add(plan.plan_version);
    const previous = all.filter((other) => other.plan_version < plan.plan_version).at(-1) ?? null;
    const why = previous ? reasonOf(reason) : null;
    items.push({ key: `plan-${plan.plan_version}`, type: "plan", at, plan, previous, reason: why, ends: !approved });
    reason = null;
  }

  function addMissingPlans(before) {
    for (const plan of all) {
      const inLog = log.some((event) => event.event === "plan_proposed" && event.message?.plan_version === plan.plan_version);
      if (!inLog && !placed.has(plan.plan_version) && plan.made_at < before) addPlan(plan, plan.made_at);
    }
  }

  for (const event of rows) {
    addMissingPlans(event.at);
    if (event.event === "plan_proposed" && event.message) {
      const { plan_version } = event.message;
      if (!placed.has(plan_version)) addPlan(all.find((plan) => plan.plan_version === plan_version), event.at);
    }
    if (REASONS.has(event.event) || event.message?.decision === "edit") reason = event;
    if (DECISIONS.has(event.event) && approves(event)) approved = true;
    const item = itemOf(event, { mission, log });
    if (item) items.push({ key: `event-${event.seq}`, at: event.at, ...item });
  }
  addMissingPlans(Infinity);
  return items;
}

/** When the planner began: the last row that sent the mission back to planning. null when the log does not say. */
export function planningSince(log = []) {
  const start = log.findLastIndex((event) => STARTS_PLANNING.has(event.event));
  if (start < 0) return null;
  if (log[start].event !== "operator_message") return log[start].at;
  /* A message waits for the running task or stage. The planner begins when that work has ended. */
  return log.slice(start).findLast((event, i) => i === 0 || ENDS_WORK.has(event.event)).at;
}

/** null: the box takes a goal, or a message while the mission runs. */
export function goalBlock({ mission, conn }) {
  if (conn?.up === false) return { reason: `${SERVICES.exec.name} does not answer. ${SERVICES.exec.still}` };
  if (!mission) return { reason: "Reading the mission state ..." };
  const { mission_id, state } = mission;
  if (!mission_id || state === "ended" || RUNNING.has(state)) return null;
  if (state === "planning") return { reason: "Hive is planning." };
  if (state === "clarifying") return { reason: "Answer the question above." };
  if (state === "awaiting_approval") return { reason: "Approve, change or reject the plan above." };
  if (state === "ending") return { reason: "The mission is ending." };
  if (!state) return { reason: "The mission state is not reported." };
  return { reason: means("executive:mission_state", state) };
}

/** True while the box sends messages to a running mission instead of a goal. */
export const takesMessages = (mission) => Boolean(mission?.mission_id) && RUNNING.has(mission.state);
