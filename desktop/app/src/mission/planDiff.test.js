// Tests the difference between two versions of a plan.
import { describe, expect, it } from "vitest";
import { caseLines, missionPlan } from "../testing/fixtures.js";
import { planDiff } from "./planDiff.js";

const ids = (tasks) => tasks.map((task) => task.task_id);

describe("planDiff", () => {
  it("finds nothing between a plan and itself", () => {
    expect(planDiff(missionPlan(), missionPlan())).toEqual({ added: [], removed: [], changed: [], same: 19 });
  });

  it("names added, removed and changed tasks and the changed fields", () => {
    const before = missionPlan();
    const after = missionPlan();
    const gone = after.tasks.shift();
    after.tasks[0].robot_id = "mule-01";
    after.tasks[0].words = "Something else";
    after.tasks.push({ ...structuredClone(after.tasks[1]), task_id: "t99" });
    const diff = planDiff(before, after);
    expect(ids(diff.added)).toEqual(["t99"]);
    expect(diff.removed).toEqual([gone]);
    expect(diff.changed).toHaveLength(1);
    expect(diff.changed[0].task_id).toBe(after.tasks[0].task_id);
    expect([...diff.changed[0].fields].sort()).toEqual(["robot_id", "words"]);
    expect(diff.same).toBe(17);
  });

  it("does not count another order of the fields as a change", () => {
    const after = missionPlan();
    const task = after.tasks[0];
    after.tasks[0] = Object.fromEntries(Object.entries(task).reverse());
    expect(planDiff(missionPlan(), after).changed).toEqual([]);
  });

  it("reads the repair of the case box-not-on-deck", () => {
    const next = caseLines("box-not-on-deck").find((line) => line.body?.event === "plan_proposed").body.message;
    const diff = planDiff(missionPlan(), next);
    expect(ids(diff.added)).toEqual(expect.arrayContaining(["t20", "t21", "t22"]));
    expect(ids(diff.removed)).toContain("t13");
  });
});
