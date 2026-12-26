// @vitest-environment jsdom
// Tests what the card says about the plan before it.
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { caseLines, missionPlan } from "../testing/fixtures.js";
import { PlanChanges } from "./PlanChanges.jsx";

const nextVersion = () => ({ ...missionPlan(), plan_version: 2 });
const items = (name) => within(screen.getByRole("list", { name })).getAllByRole("listitem");

describe("PlanChanges", () => {
  it("names added, changed and missing tasks, with the old value struck through", () => {
    const plan = nextVersion();
    const gone = plan.tasks.pop();
    const task = plan.tasks[0];
    const oldRobot = task.robot_id;
    task.robot_id = "mule-01";
    plan.tasks.push({ ...structuredClone(plan.tasks[1]), task_id: "t99", words: "Look from the other side" });
    render(<PlanChanges plan={plan} previous={missionPlan()} reason="The grip failed." />);

    screen.getByText("What changed from plan 1");
    screen.getByText("Why: The grip failed.");
    expect(items("Added")[0].textContent).toContain("T99");
    expect(items("Added")[0].textContent).toContain("Look from the other side");
    const change = items("Changed")[0];
    expect(change.querySelector("del").textContent).toBe(oldRobot);
    expect(change.querySelector("ins").textContent).toBe("mule-01");
    expect(items("Not in this plan")[0].querySelector("del").textContent).toBe(gone.task_id.toUpperCase());
    screen.getByText("17 tasks stay the same.");
  });

  it("writes changed checks and orders as sentences", () => {
    const plan = nextVersion();
    plan.tasks[2].success = [{ pred: "held_by", args: ["target", "rover-01/gripper"] }];
    plan.tasks[2].after = [];
    render(<PlanChanges plan={plan} previous={missionPlan()} />);
    const text = items("Changed").map((item) => item.querySelector("ins").textContent);
    expect(text).toContain("The red box is held by the gripper of rover-01");
    expect(screen.queryByText(/^Why:/)).toBeNull();
  });

  it("does not strike out words that stay the same when only a detail behind them changed", () => {
    const plan = nextVersion();
    plan.tasks[2].success[0].fresh = { after: "release_end", max_age: "M-age-box" };
    render(<PlanChanges plan={plan} previous={missionPlan()} />);
    const [change, ...others] = items("Changed");
    expect(others).toEqual([]);
    expect(change.querySelector("del")).toBeNull();
    expect(change.textContent).toMatch(/^T3, Done when: .+ The words are the same, but a detail behind them changed\.$/);
  });

  it("shows the words of a change that code made", () => {
    const plan = caseLines("box-not-on-deck").find((line) => line.body?.event === "plan_proposed").body.message;
    render(<PlanChanges plan={plan} previous={missionPlan()} />);
    screen.getByText(plan.change.words);
    expect(items("Added").length).toBeGreaterThanOrEqual(3);
    expect(items("Not in this plan")[0].textContent).toContain("Finished tasks are left out too.");
  });

  it("leaves out the groups that are empty", () => {
    render(<PlanChanges plan={nextVersion()} previous={missionPlan()} />);
    expect(screen.queryByRole("list")).toBeNull();
    screen.getByText("19 tasks stay the same.");
  });
});
