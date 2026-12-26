// Tests how states, events and plans of a mission are put together.
import { describe, expect, it } from "vitest";
import { logEvents, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { addEvent, addPlan, mergeMission } from "./merge.js";

const state = (fields) => ({ mission_id: "m12", state: "running", last_event: 10, ...fields });
const plan = (plan_version, more) => ({ schema: "hive.plan/v1", plan_version, ...more });

describe("mergeMission", () => {
  it("takes the first state as it is", () => {
    const first = missionStateAt(33);
    expect(mergeMission(null, first)).toBe(first);
  });

  it("keeps the old state when nothing came", () => {
    const old = state();
    expect(mergeMission(old, null)).toBe(old);
    expect(mergeMission(null, undefined)).toBeNull();
  });

  it("drops a state that is older than the known one", () => {
    const old = state();
    expect(mergeMission(old, state({ last_event: 9, state: "planning" }))).toBe(old);
  });

  it("takes a lower event number of another mission and nothing of the mission before", () => {
    const next = state({ mission_id: "m13", last_event: 1 });
    expect(mergeMission(state({ plan: plan(1), arena: {}, tasks: [] }), next)).toBe(next);
  });

  it("keeps plan, tasks and arena that the next state leaves out", () => {
    const old = state({ plan: plan(2), tasks: [{ task_id: "t1" }], arena: { fits: true } });
    expect(mergeMission(old, state({ last_event: 11 }))).toEqual({ ...old, last_event: 11 });
  });

  it("drops the tasks of the plan before", () => {
    const old = state({ plan: plan(2), tasks: [{ task_id: "t1" }] });
    expect(mergeMission(old, state({ last_event: 11, plan: plan(3) }))).not.toHaveProperty("tasks");
  });

  it("forgets what is over: a question, a cause, hand-ups", () => {
    const old = state({ question: {}, ask: {}, suspend_cause: "stop", hand_ups: [{}] });
    expect(mergeMission(old, state({ last_event: 11 }))).toEqual(state({ last_event: 11 }));
  });
});

describe("addPlan", () => {
  it("keeps one plan for each version, in order", () => {
    const plans = [3, 1, 2].reduce((all, n) => addPlan(all, plan(n)), []);
    expect(plans.map((p) => p.plan_version)).toEqual([1, 2, 3]);
    const again = addPlan(plans, plan(2, { goal: "later" }));
    expect(again).toHaveLength(3);
    expect(again[1].goal).toBe("later");
  });

  it("changes nothing without a plan", () => {
    const plans = [plan(1)];
    expect(addPlan(plans, undefined)).toBe(plans);
  });
});

describe("addEvent", () => {
  it("collects the log of the sample mission", () => {
    const events = logEvents();
    const all = events.reduce(addEvent, { log: [], plans: [] });
    expect(all.log).toEqual(events);
  });

  it("puts a plan that an event carries into the plans", () => {
    const message = missionPlan();
    const next = addEvent({ log: [], plans: [] }, { seq: 1, message });
    expect(next.plans).toEqual([message]);
    expect(addEvent(next, { seq: 2, message: { schema: "hive.goal/v1" } }).plans).toBe(next.plans);
  });

  it("keeps the last 500 events", () => {
    let all = { log: [], plans: [] };
    for (let seq = 1; seq <= 502; seq += 1) all = addEvent(all, { seq });
    expect(all.log).toHaveLength(500);
    expect(all.log[0].seq).toBe(3);
  });
});
