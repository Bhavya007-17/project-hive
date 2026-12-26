// @vitest-environment jsdom
// The strip of stages: a word for each state, and one stage marked as the current one.
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { missionPlan, missionStateAt } from "../testing/fixtures.js";
import { StageStrip } from "./StageStrip.jsx";

const plan = missionPlan();
const current = () => screen.getAllByRole("listitem").filter((item) => item.getAttribute("aria-current") === "step");

it("shows a stage that is done, the one that runs and those that have not started", () => {
  render(<StageStrip plan={plan} tasks={missionStateAt(77).tasks} />);
  const items = screen.getAllByRole("listitem").map((item) => item.textContent);
  expect(items[0]).toMatch(/^Done1\. /);
  expect(items[1]).toMatch(/^Running2\. /);
  expect(items[2]).toMatch(/^Not started3\. /);
  expect(current()).toHaveLength(1);
  expect(current()[0].textContent).toBe(items[1]);
});

it("marks no stage before the start and after the end", () => {
  const { rerender } = render(<StageStrip plan={plan} tasks={missionStateAt(33).tasks} />);
  expect(screen.getAllByText("Not started")).toHaveLength(4);
  expect(current()).toHaveLength(0);
  rerender(<StageStrip plan={plan} tasks={missionStateAt(333).tasks} />);
  expect(screen.getAllByText("Done")).toHaveLength(4);
  expect(current()).toHaveLength(0);
});

it.each([
  ["failed", "Failed"],
  ["interrupted", "Interrupted"],
])("a stage with a task that is %s says so", (state, words) => {
  render(<StageStrip plan={plan} tasks={[{ task_id: "t1", state }]} />);
  expect(current()[0].textContent).toMatch(new RegExp(`^${words}`));
});

it("draws nothing without a plan", () => {
  const { container } = render(<StageStrip plan={null} tasks={[]} />);
  expect(container.innerHTML).toBe("");
});
