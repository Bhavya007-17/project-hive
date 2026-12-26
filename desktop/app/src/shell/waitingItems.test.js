// What waits for a person, worked out from the shared examples and the mission script.
import { expect, test } from "vitest";
import { caseLines, example, fleetStatus, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { deckStuck, noteStops, waitingItems } from "./waitingItems.js";

const plans = [missionPlan()];
const items = (mission, more = {}) => waitingItems({ mission, runs: [], fleet: null, plans, ...more });
const brief = (list) => list.map(({ id, kind, route }) => [kind, id, route.join("/")]);
const caseStates = (id) => caseLines(id).filter((line) => line.schema === "hive.mission_state/v1").map((line) => line.body);
const handUp = (file, change) => ({
  attempt_id: "m12.r1.t8.a1",
  robot_id: "rover-01",
  hand_up: { ...example("executive", file), ...change },
});

test("nothing waits without a mission, while it runs, or after its end", () => {
  expect(items(null)).toEqual([]);
  expect(items(missionStateAt(1))).toEqual([]);
  expect(items(missionStateAt(33))).toEqual([]);
  expect(items(missionStateAt(333))).toEqual([]);
  expect(waitingItems({ mission: null, runs: null, fleet: null, plans: [] })).toEqual([]);
});

test("a plan waits for approval under its own version", () => {
  expect(brief(items(missionStateAt(31), { plans: [] }))).toEqual([["approval", "plan-1", "mission"]]);
  const newer = { ...missionPlan(), plan_version: 2 };
  expect(items(missionStateAt(31), { plans: [missionPlan(), newer] })[0].id).toBe("plan-2");
});

test("a question about the goal and a robot that is unsure both ask", () => {
  const question = example("executive", "question--which-box");
  const mission = { ...missionStateAt(33), state: "clarifying", question };
  expect(brief(items(mission))).toEqual([["question", question.question_id, "mission"]]);

  const unsure = { ...missionStateAt(33), hand_ups: [handUp("hand_up--two-boxes")] };
  expect(brief(items(unsure))).toEqual([["question", "m12.r1.t8.a1", "mission"]]);
  expect(items(unsure)[0].words).toBe(example("executive", "hand_up--two-boxes").words);
});

test("a robot that waits for a grant or has failed asks no person", () => {
  const hand_ups = [handUp("hand_up--waits-for-deck"), handUp("hand_up--grasp-failed", { kind: "failed" })];
  expect(items({ ...missionStateAt(33), hand_ups })).toEqual([]);
});

test("a suspended mission says why", () => {
  const [item] = items(example("executive", "mission_state--suspended"));
  expect(brief([item])).toEqual([["blocked", "suspended-stop_all", "mission"]]);
  expect(item.words.length).toBeGreaterThan(5);
});

test("each running person task waits, with the words of the plan", () => {
  for (const [line, id] of [[77, "t2"], [158, "t9"], [168, "t10"], [286, "t17"]]) {
    const [item, ...others] = items(missionStateAt(line));
    expect(others).toEqual([]);
    expect(brief([item])).toEqual([["blocked", `m12-${id}`, "mission"]]);
    expect(item.words).toBe(plans[0].tasks.find((task) => task.task_id === id).words);
  }
});

test("after the approval the robots that are still stopped wait for a person, and the mule that is placed later does not", () => {
  const fleet = fleetStatus(); // all three robots start stopped
  const stopped = items(missionStateAt(33), { fleet });
  expect(brief(stopped)).toEqual([
    ["blocked", "rearm-rover-01", "fleet/rover-01"],
    ["blocked", "rearm-drone-01", "fleet/drone-01"],
  ]);
  expect(stopped[0].title).toBe("rover-01 is still stopped");

  const alerted = { "rover-01": { stop: "confirmed", alert: "m12" } };
  expect(items(missionStateAt(33), { fleet, stops: alerted }).map((item) => item.kind)).toEqual(["blocked", "stop"]);
});

test("an old fleet status does not say that a robot is still stopped", () => {
  const fleet = fleetStatus();
  expect(items(missionStateAt(33), { fleet, now: fleet.sent_at + 1 })).toHaveLength(2);
  expect(items(missionStateAt(33), { fleet, now: fleet.sent_at + 600 })).toEqual([]);
});

test("the robot of a failed task is still stopped only until something has settled the failure", () => {
  const mission = { ...missionStateAt(33), tasks: plans[0].tasks.map(({ task_id }) => ({ task_id, state: task_id === "t16" ? "failed" : "done" })) };
  const fleet = fleetStatus();
  expect(brief(items(mission, { fleet, log: [] }))).toEqual([["blocked", "rearm-mule-01", "fleet/mule-01"]]);
  expect(items(mission, { fleet, log: [{ event: "recovery", task_id: "t16" }] })).toEqual([]);
});

test("nobody is asked to re-arm a robot while a person is on the floor or the plan waits for approval", () => {
  const fleet = fleetStatus();
  expect(brief(items(missionStateAt(158), { fleet }))).toEqual([["blocked", "m12-t9", "mission"]]);
  expect(brief(items(missionStateAt(31), { fleet, plans: [] }))).toEqual([["approval", "plan-1", "mission"]]);
});

test("the deck is stuck only when code has asked the lead and its holder is no longer at work", () => {
  const asks = caseStates("box-not-on-deck").find((state) => state.ask);
  expect(deckStuck(asks)?.grant_id).toBe("mule_deck-1");
  expect(brief(items(asks))).toEqual([
    ["question", "ask-PROOF_FAILED-t15", "mission"],
    ["blocked", "deck-mule_deck-1", "mission"],
  ]);

  const repairs = caseStates("box-not-on-deck")[0];
  expect(repairs.grants[0].resource).toBe("mule_deck");
  expect(deckStuck(repairs)).toBeNull();
  expect(deckStuck(caseStates("wifi-gap")[0])).toBeNull();
  expect(deckStuck(null)).toBeNull();

  const tasks = asks.tasks.map((task) => (task.attempt_id === asks.grants[0].holder ? { ...task, attempt_state: "working" } : task));
  expect(deckStuck({ ...asks, tasks })).toBeNull();
});

test("an ask without a held deck is only a question", () => {
  const asks = caseStates("robot-changed").find((state) => state.ask);
  expect(brief(items(asks))).toEqual([["question", "ask-SKILL_PAUSED-t13", "mission"]]);
});

test("onboarding runs wait for an approval or a hand", () => {
  const waits = example("onboarding", "onboarding_run--waits-for-person");
  const list = waitingItems({
    mission: null,
    fleet: null,
    plans: [],
    runs: [
      waits,
      { ...waits, run_id: "c8", state: "reviewing", waits_for: undefined, now: undefined },
      { ...waits, run_id: "c9", waits_for: "motion_lease" },
      { ...waits, run_id: "c10", waits_for: "rearm", now: undefined },
      example("onboarding", "onboarding_run--button-held"),
    ],
  });
  expect(brief(list)).toEqual([
    ["blocked", "run-c7-pick_box", "composer/run/c7/tests"],
    ["approval", "run-c8-reviewing", "composer/run/c8"],
    ["blocked", "run-c10-rearm", "composer/run/c10/tests"],
  ]);
});

/* The items after a row of fleet statuses, as a window sees them one after the other. */
function afterStops(mission, ...statuses) {
  const stops = statuses.reduce((old, fleet) => noteStops(old, { mission, fleet, plans }), {});
  return waitingItems({ mission, runs: [], fleet: statuses.at(-1), plans, stops }).filter((item) => item.kind === "stop");
}

const rover = (stop, latch_epoch = 13) => fleetStatus({ "rover-01": { stop, latch_epoch, stop_cause: "physical_stop" } });

test("a robot that stops in the middle of a mission is an alert, until it is re-armed", () => {
  const mission = missionStateAt(33);
  const [item, ...others] = afterStops(mission, rover("none"), rover("stopping"), rover("confirmed"));
  expect(others).toEqual([]);
  expect(brief([item])).toEqual([["stop", "stop-rover-01-13", "fleet/rover-01"]]);
  expect(afterStops(mission, rover("none"), rover("stopping"), rover("none"))).toEqual([]);
});

test("the alert gives the cause in the words of the list, and an unknown or missing cause as that", () => {
  const mission = missionStateAt(33);
  const cause = (stop_cause) => (stop) => fleetStatus({ "rover-01": { stop, stop_cause } });
  const words = (status) => afterStops(mission, status("none"), status("confirmed"))[0].words;
  expect(words(cause("physical_stop"))).toMatch(/^The red button/);
  expect(words(cause("unknown"))).toBe("The cause is unknown.");
  const bare = (stop) => {
    const status = fleetStatus({ "rover-01": { stop } });
    delete status.robots.find((robot) => robot.robot_id === "rover-01").stop_cause;
    return status;
  };
  expect(words(bare)).toBe("The cause is not reported.");
});

test("a robot that was already stopped, or stops without a mission, is no alert", () => {
  expect(afterStops(missionStateAt(33), rover("confirmed"), rover("confirmed", 14))).toEqual([]);
  expect(afterStops(null, rover("none"), rover("confirmed"))).toEqual([]);
});

test("an unknown value in between neither starts nor ends an alert", () => {
  const mission = missionStateAt(33);
  expect(afterStops(mission, rover("none"), rover("unknown"))).toEqual([]);
  expect(afterStops(mission, rover("none"), rover("unknown"), rover("confirmed"))).toHaveLength(1);
});

test("a stop keeps its number while the gateway is silent", () => {
  const ids = (...statuses) => afterStops(missionStateAt(33), rover("none", 12), ...statuses).map((item) => item.id);
  const silent = rover("unknown", "unknown");
  expect(ids(rover("confirmed"), silent)).toEqual(["stop-rover-01-13"]);
  expect(ids(rover("confirmed"), silent, rover("confirmed"))).toEqual(["stop-rover-01-13"]);
  expect(ids(rover("confirmed"), silent, rover("confirmed", 14))).toEqual(["stop-rover-01-14"]);
});

test("a stop of the last mission is no alert in the next one, also when nobody heard the robot at the end", () => {
  const m12 = missionStateAt(33);
  const m13 = { ...missionStateAt(19), mission_id: "m13" };
  const silent = rover("unknown", "unknown");
  const alerts = (...pages) => {
    let stops = {};
    return pages.map(([mission, fleet]) => {
      stops = noteStops(stops, { mission, fleet, plans });
      return waitingItems({ mission, runs: [], fleet, plans, stops }).filter((item) => item.kind === "stop").map((item) => item.id);
    });
  };
  const stopped = [[m12, rover("none", 12)], [m12, rover("confirmed")], [m12, silent]];
  const next = [[m13, silent], [m13, rover("confirmed")], [m13, rover("none")], [m13, rover("confirmed", 14)]];
  const inNext = [[], [], [], ["stop-rover-01-14"]];
  expect(alerts(...stopped, [{ ...m12, state: "ended" }, silent], ...next).slice(3)).toEqual([[], ...inNext]);
  expect(alerts(...stopped, ...next).slice(3)).toEqual(inNext); // a window that slept while the mission ended
});

test("the stop that belongs to a battery swap or a carried robot is no alert", () => {
  const drone = (stop) => fleetStatus({ "drone-01": { stop } });
  const mule = (stop) => fleetStatus({ "mule-01": { stop } });
  expect(afterStops(missionStateAt(158), drone("none"), drone("confirmed"))).toEqual([]);
  expect(afterStops(missionStateAt(168), mule("none"), mule("confirmed"))).toEqual([]);
  expect(afterStops(missionStateAt(158), mule("none"), mule("confirmed"))).toHaveLength(1);
});

test("nothing new gives the same object back, so that a screen does not redraw", () => {
  const mission = missionStateAt(33);
  const stops = noteStops({}, { mission, fleet: rover("none"), plans });
  expect(noteStops(stops, { mission, fleet: rover("none"), plans })).toBe(stops);
});
