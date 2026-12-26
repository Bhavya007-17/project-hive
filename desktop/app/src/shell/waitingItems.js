// What waits for a person right now, worked out from the slices. Exactly four kinds: approval, question, blocked, stop.
import { means } from "../api/words.js";
import { fleetIsOld, stoppedRobots } from "../live/liveModel.js";
import { taskName } from "../ui/text.js";

const IN_PROGRESS = new Set(["submitted", "working", "input_required"]);
const NO_ANSWER_WANTED = new Set(["awaiting_grant", "failed"]);
const RUN_WAITS = new Set(["person_step", "start_button", "rearm"]);
const STOP_IS_EXPECTED = new Set(["swap_battery", "place_robot"]);

const isRunning = (mission) => Boolean(mission?.mission_id) && mission.state !== "ended";

/* The deck stays held after its holder's attempt is over, and code has asked the lead: only a person can free it. */
export function deckStuck(mission) {
  if (!mission?.ask) return null;
  const grant = mission.grants?.find((entry) => entry.resource === "mule_deck");
  if (!grant) return null;
  const holder = mission.tasks?.find((task) => task.attempt_id === grant.holder);
  return IN_PROGRESS.has(holder?.attempt_state) ? null : grant;
}

function personTasks(mission, plan) {
  const running = new Set((mission.tasks ?? []).filter((task) => task.state === "running").map((task) => task.task_id));
  return (plan?.tasks ?? []).filter((task) => task.kind === "person" && running.has(task.task_id));
}

/* The state can still carry the plan of before while the next version has already come in with the log. */
function planOf(mission, plans) {
  const newest = plans?.at(-1);
  return newest && !(mission.plan?.plan_version >= newest.plan_version) ? newest : (mission.plan ?? null);
}

function missionItems(mission, plan) {
  const items = [];
  const add = (kind, id, title, words) => items.push({ id, kind, title, words, route: ["mission"] });

  if (mission.state === "awaiting_approval" && plan) {
    add("approval", `plan-${plan.plan_version}`, "A plan waits for your approval", `Plan ${plan.plan_version} of mission ${mission.mission_id}.`);
  }
  if (mission.question) add("question", mission.question.question_id, "A question about the goal", mission.question.words);
  for (const { attempt_id, robot_id, hand_up } of mission.hand_ups ?? []) {
    if (!NO_ANSWER_WANTED.has(hand_up.kind)) add("question", attempt_id, `${robot_id} asks`, hand_up.words);
  }
  if (mission.ask) {
    const { reason, task_id, words } = mission.ask;
    add("question", `ask-${reason}-${task_id ?? "mission"}`, "The Executive asks", words);
  }
  if (mission.state === "suspended") {
    const about = mission.suspend_robot_id ? `${mission.suspend_robot_id}: ` : "";
    const why = means("executive:suspend_cause", mission.suspend_cause);
    add("blocked", `suspended-${mission.suspend_cause}`, "The mission is suspended", about + why);
  }
  const deck = deckStuck(mission);
  if (deck) {
    add("blocked", `deck-${deck.grant_id}`, "The deck is stuck", `${deck.robot_id} still holds the mule's deck. A person must free it.`);
  }
  for (const task of personTasks(mission, plan)) {
    add("blocked", `${mission.mission_id}-${task.task_id}`, `${taskName(task.task_id)} waits for a person`, task.words);
  }
  return items;
}

function runItems(run) {
  const items = [];
  if (run.state === "reviewing" || run.state === "approving") {
    items.push({
      id: `run-${run.run_id}-${run.state}`,
      kind: "approval",
      title: `${run.robot_id} waits for your approval`,
      words: means("onboarding:run_state", run.state),
      route: ["composer", "run", run.run_id],
    });
  }
  if (RUN_WAITS.has(run.waits_for)) {
    items.push({
      id: `run-${run.run_id}-${run.now?.test_id ?? run.waits_for}`,
      kind: "blocked",
      title: `The calibration of ${run.robot_id} waits`,
      words: means("onboarding:wait_reason", run.waits_for),
      route: ["composer", "run", run.run_id, "tests"],
    });
  }
  return items;
}

const isAlert = (stops, mission, robotId) => stops[robotId]?.alert === mission.mission_id;

/* Follows each robot's stop, because only a change from "none" is an alert: a robot that was stopped before the mission is not.
   stops: { [robot_id]: { stop, epoch, alert } }, with the last known number of the stop and the mission in which it is an alert.
   Gives the same object back when nothing changed. */
export function noteStops(stops, { mission, fleet, plans }) {
  const running = isRunning(mission);
  const expected = new Set(
    running
      ? personTasks(mission, planOf(mission, plans))
          .filter((task) => STOP_IS_EXPECTED.has(task.person?.step))
          .flatMap((task) => task.person.about ?? [])
      : [],
  );
  let next = stops;
  for (const { robot_id, stop, latch_epoch } of fleet?.robots ?? []) {
    if (stop.value === "unknown") continue;
    const before = stops[robot_id];
    const epoch = latch_epoch.value === "unknown" ? before?.epoch : latch_epoch.value;
    const stopped = stop.value !== "none";
    const fell = stopped && before?.stop === "none" && !expected.has(robot_id);
    const alert = running && stopped && (fell || isAlert(stops, mission, robot_id)) ? mission.mission_id : null;
    if (before?.stop !== stop.value || before.epoch !== epoch || before.alert !== alert) next = { ...next, [robot_id]: { stop: stop.value, epoch, alert } };
  }
  return next;
}

/* "unknown" is a value of every field of the fleet status, not a word of the list. */
function causeWords(cause) {
  if (!cause) return "The cause is not reported.";
  return cause.value === "unknown" ? "The cause is unknown." : means("gateway:latch_cause", cause.value);
}

function stopItems(mission, fleet, stops) {
  return (fleet?.robots ?? [])
    .filter((robot) => isAlert(stops, mission, robot.robot_id))
    .map((robot) => ({
      id: `stop-${robot.robot_id}-${stops[robot.robot_id].epoch}`,
      kind: "stop",
      title: `${robot.robot_id} was stopped`,
      words: causeWords(robot.stop_cause),
      route: ["fleet", robot.robot_id],
    }));
}

/* A robot whose stop is already an alert is not named twice. An old fleet status does not say what is "still" so. */
function rearmItems(mission, plan, { fleet, log, now, stops }) {
  if (fleetIsOld(fleet, now)) return [];
  return stoppedRobots(mission, plan, fleet, log)
    .filter(({ robotId }) => !isAlert(stops, mission, robotId))
    .map(({ robotId }) => ({
      id: `rearm-${robotId}`,
      kind: "blocked",
      title: `${robotId} is still stopped`,
      words: "Look at it and re-arm it. Its next task starts only after that.",
      route: ["fleet", robotId],
    }));
}

export function waitingItems({ mission, runs, fleet, plans, log, now, stops = {} }) {
  const live = isRunning(mission);
  return [
    ...(live ? missionItems(mission, planOf(mission, plans)) : []),
    ...(live ? rearmItems(mission, planOf(mission, plans), { fleet, log, now, stops }) : []),
    ...(runs ?? []).flatMap(runItems),
    ...(live ? stopItems(mission, fleet, stops) : []),
  ];
}
