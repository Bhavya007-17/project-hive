// What the screen of a running mission works out from the state, the plan, the log and the fleet status. Pure functions.
import { margin, word } from "../api/words.js";

const ATTEMPT_OPEN = new Set(["submitted", "working", "input_required"]);
const SETTLED = new Set(["done", "skipped"]);
const OVER = new Set(["done", "failed"]);
const APPROVED = new Set(["plan_approved", "replan_approved"]);
/* These two person steps put a robot in its place, so it is not needed before them. "pilot_ready" brings no robot in. */
const BRINGS_IN = new Set(["place_robot", "swap_battery"]);
/* A goal may say "target", "target.last_spot" or "{pose}" where the proof has the id. */
const FILLED_IN_LATER = /^(target(\.|$)|\{)/;

/** One row for each task in the order of the stages, then the lines whose task is not in this plan. */
export function taskRows(plan, tasks) {
  const lines = new Map((tasks ?? []).map((line) => [line.task_id, line]));
  const rows = (plan?.tasks ?? []).map((task) => {
    const line = lines.get(task.task_id) ?? null;
    lines.delete(task.task_id);
    return { task, line };
  });
  rows.sort((a, b) => a.task.stage - b.task.stage);
  return [...rows, ...[...lines.values()].map((line) => ({ task: null, line }))];
}

function sameCheck(wanted, tested) {
  if (wanted.pred !== tested.pred || Boolean(wanted.negate) !== Boolean(tested.negate)) return false;
  const first = wanted.args[0];
  return first === tested.args[0] || FILLED_IN_LATER.test(first ?? "");
}

/**
 * The proof of a task: the one of its line, else the newest one in the log. The log also holds proofs of what had to be true
 * before the work and of older attempts. With `task` those are left out, because they do not show that the task is done.
 * A new plan may ask for a task again, for example the pilot's "ready". A person step has no attempt to tell the two apart by,
 * so while such a task is open only what came after the newest approval counts.
 */
export function newestProof(taskId, line, log, task) {
  if (line?.proof) return line.proof;
  const again = line && !line.attempt_id && !OVER.has(line.state);
  for (const event of [...(log ?? [])].reverse()) {
    if (again && APPROVED.has(event.event) && event.message?.decision === "approve") return null;
    const proof = event.message;
    if (event.event !== "proof" || event.task_id !== taskId || !proof?.checks) continue;
    if (line?.attempt_id && proof.attempt_id !== line.attempt_id) continue;
    if (task && !proof.checks.some(({ check }) => task.success.some((wanted) => sameCheck(wanted, check)))) continue;
    return proof;
  }
  return null;
}

/**
 * A look for the case that another task stays unproven is not needed once that task is proved. The end of a mission also marks
 * every task "skipped" that never ran. Those count as open, or a mission that was ended early would look like a delivery.
 */
function notNeeded(row, rows) {
  const first = row.line?.state === "skipped" && rows.find((other) => other.task && other.task.task_id === row.task?.only_if_unproven);
  if (!first) return false;
  return first.line?.state === "done" ? first.line.proof?.verdict !== "unproven" : notNeeded(first, rows);
}

/** A failed task counts as finished when the look that was planned for this case is done. */
function finished(row, rows) {
  if (row.line?.state === "done" || notNeeded(row, rows)) return true;
  if (row.line?.state !== "failed") return false;
  return rows.some((spare) => {
    if (!row.task || spare.task?.only_if_unproven !== row.task.task_id) return false;
    return spare.line?.state === "done" || (spare.line?.state === "failed" && finished(spare, rows));
  });
}

/** Its checks stayed open, and the look that was planned for this case is still to come: the stage goes on with that look. */
function lookFollows(row, rows) {
  if (!row.task || row.line?.state !== "failed" || row.line.reason !== "PROOF_FAILED") return false;
  const spares = rows.filter((spare) => spare.task?.only_if_unproven === row.task.task_id);
  return spares.some((spare) => !OVER.has(spare.line?.state) || lookFollows(spare, rows));
}

/** Where each stage stands: "waiting", "running", "failed", "interrupted" or "done". */
export function stageStates(plan, tasks) {
  const rows = taskRows(plan, tasks);
  return (plan?.stages ?? []).map((stage) => {
    const own = rows.filter((row) => row.task?.stage === stage.stage);
    const open = own.filter((row) => !finished(row, own)).map((row) => (lookFollows(row, own) ? "waiting" : (row.line?.state ?? "waiting")));
    let state = "running";
    if (open.length === 0) state = "done";
    else if (!open.includes("running")) {
      if (open.includes("failed")) state = "failed";
      else if (open.includes("interrupted")) state = "interrupted";
      else if (open.length === own.length) state = "waiting";
      else if (open.includes("skipped")) state = "interrupted";
    }
    return { stage, state, rows: own, finished: own.length - open.length };
  });
}

export const isAtWork = (attemptState) => ATTEMPT_OPEN.has(attemptState);

/** The grant's holder is no longer at work: only then may a person free the right. */
export const holderDone = (grant, tasks) => !isAtWork((tasks ?? []).find((line) => line.attempt_id === grant.holder)?.attempt_state);

/** The tasks that share the mule's deck, and the grant of its holder. null when no task of the plan needs the deck. */
export function deckHandoff(plan, tasks, grants) {
  const rows = taskRows(plan, tasks).filter((row) => row.task);
  const deck = rows.filter((row) => row.task.needs?.includes("mule_deck"));
  if (deck.length === 0) return null;
  const now = deck.find((row) => !SETTLED.has(row.line?.state)) ?? deck.at(-1);
  const id = now.task.handoff_id;
  return {
    tasks: id ? rows.filter((row) => row.task.handoff_id === id) : [now],
    holder: (grants ?? []).find((grant) => grant.resource === "mule_deck") ?? null,
  };
}

const approves = (event) => APPROVED.has(event.event) && event.message?.decision === "approve";

/**
 * The plan that the mission runs by, or null. A plan from the log counts only with its approval. The app may still keep a proposal
 * that the Executive has dropped, because most answers leave the plan out. A mission that executes has an approved plan, but the
 * approval can come to the log after the state.
 */
export function approvedPlan(mission, plans, log) {
  const approved = new Set(log.filter(approves).map((event) => event.message.plan_version));
  const kept = mission.plan;
  const isProposal = (event) => event.event === "plan_proposed" && event.message?.plan_version === kept?.plan_version;
  const onlyProposed = mission.state !== "executing" && !approved.has(kept?.plan_version) && log.some(isProposal);
  if (kept && !onlyProposed) return kept;
  return plans.findLast((plan) => approved.has(plan.plan_version)) ?? null;
}

/** A row "recovery" after the start of the failed attempt says how the mission goes on. A later plan has its own lines. */
function failureSettled(line, log) {
  const began = log.findLastIndex((event) => event.event === "dispatch_intent" && event.message?.attempt_id === line.attempt_id);
  return log.slice(began + 1).some((event) => event.event === "recovery" && event.task_id === line.task_id);
}

/**
 * Robots that unfinished tasks need and that may not move yet: [{ robotId, stop, mode }]. A value nobody reported is undefined.
 * The rule is the one of the Executive (_robots() in resume.py): in plan order, the first unfinished task that concerns a robot decides.
 * Its own task: it must be ready. A step that brings it in: not yet. A battery change after a flight does not cover the flight.
 * A failed task is unfinished until something has settled the failure.
 */
export function robotsToRearm(plan, tasks, fleet, log = []) {
  const lines = new Map((tasks ?? []).map((line) => [line.task_id, line]));
  const mustBeReady = new Map();
  const decide = (id, must) => {
    if (!mustBeReady.has(id)) mustBeReady.set(id, must);
  };
  for (const task of plan?.tasks ?? []) {
    const line = lines.get(task.task_id);
    if (SETTLED.has(line?.state) || (line?.state === "failed" && failureSettled(line, log))) continue;
    if (task.robot_id) decide(task.robot_id, true);
    if (BRINGS_IN.has(task.person?.step)) (task.person.about ?? []).forEach((id) => decide(id, false));
  }
  return [...mustBeReady.keys()]
    .filter((id) => mustBeReady.get(id))
    .map((robotId) => {
      const robot = fleet?.robots?.find((entry) => entry.robot_id === robotId);
      return { robotId, stop: robot?.stop.value, mode: robot?.mode.value };
    })
    .filter(({ stop, mode }) => stop !== "none" || mode !== "agent");
}

/** True while the fleet status reports a stop of this robot that a person has to release. */
export function isStopped(fleet, robotId) {
  const stop = fleet?.robots?.find((robot) => robot.robot_id === robotId)?.stop.value;
  return Boolean(stop) && stop !== "none" && stop !== "unknown";
}

/**
 * Robots start stopped, and a person's step on the floor stops the robots it is about. The mission runs on, but these robots
 * wait until somebody has looked at them and re-armed them. Empty while a person is on the floor, and in every other state.
 */
export function stoppedRobots(mission, plan, fleet, log) {
  if (mission?.state !== "executing") return [];
  const personAtWork = taskRows(plan, mission.tasks).some(({ task, line }) => task?.kind === "person" && line?.state === "running");
  if (personAtWork) return [];
  return robotsToRearm(plan, mission.tasks, fleet, log).filter(({ robotId }) => isStopped(fleet, robotId));
}

export const unknownCount = (tasks) => (tasks ?? []).filter((line) => line.attempt_state === "unknown").length;

/** Who decided or answered: "code", "model" or the name of the person. null when the event does not say. */
export function answeredBy(event) {
  const by = event?.decided_by ?? event?.message?.answered_by;
  if (by === "code" || by === "envelope") return "code";
  if (by === "model") return "model";
  return event?.operator_name ?? event?.message?.operator_name ?? (by === "lead" ? "the lead" : null);
}

/* These two stop every robot, so their line names none. */
const WHOLE_FLEET = new Set(["stop_all", "app_gone"]);

/**
 * Every cause since the last Resume that still holds, the first one first: [{ cause, robots }]. The stop of another robot counts
 * only while that robot is in `waiting` (robotsToRearm): not once it is re-armed, and not before the mission needs it.
 */
export function suspendCauses(mission, log, waiting) {
  const awaited = new Set(waiting.map(({ robotId }) => robotId));
  const causes = new Map();
  const add = (cause, robotId) => {
    if (!cause) return;
    if (!causes.has(cause)) causes.set(cause, new Set());
    if (robotId && !WHOLE_FLEET.has(cause)) causes.get(cause).add(robotId);
  };
  add(mission.suspend_cause, mission.suspend_robot_id);
  const own = (log ?? []).filter((event) => event.mission_id === mission.mission_id);
  const resumed = own.map((event) => event.event).lastIndexOf("resume_requested");
  const since = own.slice(resumed + 1);
  since.forEach((event, i) => {
    const over = since.slice(i + 1).some((later) => later.event === "rearm_seen" && later.robot_id === event.robot_id);
    if (event.event === "suspended" || (event.event === "stop_seen" && !over && awaited.has(event.robot_id))) add(event.cause, event.robot_id);
  });
  return [...causes].map(([cause, robots]) => ({ cause, robots: [...robots] }));
}

/** The fleet status comes once a second. Without a new one for as long as telemetry may be old, it says nothing about now. */
export const fleetIsOld = (fleet, now) => !fleet || now - fleet.sent_at > margin("M-age-telemetry").start;

/** The budget that a class of failures uses, with what is left of it, or null. */
export function budgetLeft(recoveryClass, budgets) {
  const named = String(word("executive:recovery_class", recoveryClass).budget ?? "").split(", ");
  return (budgets ?? []).find((entry) => named.includes(entry.margin)) ?? null;
}

const plain = (id) => String(id ?? "").replaceAll("_", " ");

function sourceWords(evidence) {
  if (evidence.state_read) return `Read from ${evidence.state_read}.`;
  if (evidence.world_answer) return `Answer of the shared map: ${evidence.world_answer}.`;
  return undefined;
}

/** What a proof rests on, as entries for WhyDialog. The pictures a judge model objected to come last. */
export function proofEvidence(proof) {
  const objected = proof.objection?.observation_ids ?? [];
  const own = proof.checks.flatMap(({ evidence }) =>
    evidence.map((entry) => ({
      observationId: entry.observation_id,
      robotId: entry.robot_id,
      sensor: plain(entry.sensor),
      capturedAt: entry.captured_at,
      hasPicture: entry.has_picture === true || objected.includes(entry.observation_id),
      words: sourceWords(entry),
    })),
  );
  const seen = new Set();
  const once = own.filter(({ observationId }) => !observationId || (!seen.has(observationId) && seen.add(observationId)));
  return [...once, ...pictures(objected.filter((id) => !seen.has(id)))];
}

/** Entries for WhyDialog from bare observation ids. Nothing says whether a picture is kept, so the dialog tries to load it. */
export const pictures = (ids, robotId) => (ids ?? []).map((observationId) => ({ observationId, robotId, hasPicture: true }));
