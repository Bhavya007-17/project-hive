// @vitest-environment jsdom
// Tests the work list: groups, progress, one state per test, and why a test waits.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { example } from "../testing/fixtures.js";
import { TestList } from "./TestList.jsx";

const plan = example("onboarding", "test_plan--rover");
const run = example("onboarding", "onboarding_run--waits-for-person");
const show = (props = {}) => render(<TestList chosen="pick_box" onChoose={() => {}} plan={plan} results={[]} run={run} {...props} />);
const row = (name) => screen.getByRole("button", { name: new RegExp(`^${name}`) });

it("shows the tests in three groups, in the order of the plan, with the progress", () => {
  show();
  expect(screen.getByText("3 of 4 tests have a result.")).toBeTruthy();
  expect(screen.getAllByRole("heading").map((h) => h.textContent)).toEqual(["Nothing moves", "Small, slow moves", "Whole skills"]);
  expect(screen.getAllByRole("button").map((b) => b.querySelector("span span").textContent)).toEqual([
    "Streams",
    "Base motion",
    "Pick box",
    "Place on mule",
  ]);
});

it("gives each test its state in words, and why it waits", () => {
  show();
  expect(within(row("Streams")).getByText("Passed")).toBeTruthy();
  expect(within(row("Pick box")).getByText("Now")).toBeTruthy();
  expect(within(row("Place on mule")).getByText("Deferred")).toBeTruthy();
  expect(within(row("Place on mule")).getByText("Waits for mule-01.")).toBeTruthy();
});

it("says what a test needs while it has not run", () => {
  show({ run: example("onboarding", "onboarding_run--button-held") });
  expect(within(row("Pick box")).getByText("Not run")).toBeTruthy();
  expect(within(row("Pick box")).getByText("Needs Base motion")).toBeTruthy();
});

it("shows why a test failed, also when only the result says it", () => {
  const tests = [{ test_id: "pick_box", result: "failed" }];
  show({ run: { ...run, now: undefined, tests }, results: [example("onboarding", "test_result--pick-failed")] });
  expect(within(row("Pick box")).getByText("The gripper closed beside the box.")).toBeTruthy();
});

it("gives no old reason for a test that waits to run again", () => {
  show({ run: { ...run, now: undefined, tests: [{ test_id: "pick_box" }] }, results: [example("onboarding", "test_result--pick-failed")] });
  expect(within(row("Pick box")).getByText("Not run")).toBeTruthy();
  expect(screen.queryByText("The gripper closed beside the box.")).toBeNull();
});

it("names another robot under test", () => {
  const tests = plan.tests.map((test) => (test.test_id === "place_on_mule" ? { ...test, robot_id: "mule-01" } : test));
  show({ plan: { ...plan, tests } });
  expect(row("Place on mule").textContent).toContain("Skill, with mule-01");
});

it("marks the chosen test and tells which one was clicked", () => {
  const onChoose = vi.fn();
  show({ onChoose });
  expect(row("Pick box").getAttribute("aria-current")).toBe("true");
  fireEvent.click(row("Base motion"));
  expect(onChoose).toHaveBeenCalledWith("base_motion");
});
