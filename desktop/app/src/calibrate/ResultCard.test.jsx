// @vitest-environment jsdom
// Tests what a result says: values with their source and spread, why it failed, what it takes away, and the recording.
import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import { example } from "../testing/fixtures.js";
import { clock } from "../ui/text.js";
import { ResultCard } from "./ResultCard.jsx";

const passed = example("onboarding", "test_result--base-motion");
const failed = example("onboarding", "test_result--pick-failed");

it("shows each measured value with its fit error, its source and what it rests on", () => {
  render(<ResultCard result={passed} />);
  const row = within(screen.getByRole("list", { name: "Measured values" })).getByRole("listitem");
  expect(row.textContent).toContain("Base stop distance0.06 m");
  expect(row.textContent).toContain(`Measured in run c7 at ${clock(1805000400)}. Fit error 0.01 m. Rests on lidar.mount_pose.`);
  expect(screen.getByText("Passed")).toBeTruthy();
  expect(screen.getByText(/Leo stood at the physical stop/)).toBeTruthy();
});

it("names the robot that measured, and a missing fit error as not reported", () => {
  const value = example("onboarding", "measurement--deck-seen-by-rover");
  delete value.source.fit_error;
  render(<ResultCard result={{ ...passed, measured: [value] }} />);
  expect(screen.getByRole("listitem").textContent).toContain(`by ${value.source.measured_by}`);
  expect(screen.getByRole("listitem").textContent).toContain("Fit error not reported");
});

it("gives the path of the recording to copy", () => {
  render(<ResultCard result={passed} />);
  expect(screen.getByText("onboarding/c7/base_motion-1.mcap")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Copy path" })).toBeTruthy();
});

it("says why a test failed, at which step, and which skills go", () => {
  render(<ResultCard result={failed} skills={["pick"]} />);
  expect(screen.getByText("The gripper closed beside the box. This was step 2.")).toBeTruthy();
  expect(screen.getByText("The robot loses: Pick.")).toBeTruthy();
  expect(screen.getByText("Failed")).toBeTruthy();
  expect(screen.getByText("This try measured no value.")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

it("takes no skill away when a test was only broken off", () => {
  render(<ResultCard result={{ ...failed, result: "stopped", says: "The button was released." }} skills={["pick"]} />);
  expect(screen.queryByText(/The robot loses/)).toBeNull();
});
