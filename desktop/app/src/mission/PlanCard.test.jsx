// @vitest-environment jsdom
// Tests the plan card against the shared plan: stages, rows, versions, and the approval that is sent.
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fleetStatus, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { PlanCard } from "./PlanCard.jsx";

const sent = vi.hoisted(() => []);
vi.mock("../api/exec.js", () => ({
  approvePlan: async (plan, choice) => sent.push(["approve", plan.plan_version, plan.digest, choice]),
  editPlan: async (plan, words) => sent.push(["edit", plan.digest, words]),
  rejectPlan: async (plan, words) => sent.push(["reject", plan.digest, words]),
}));
afterEach(() => sent.splice(0));

const waitingState = () => ({ ...missionStateAt(31), plan: missionPlan() });
const card = (props = {}) => render(<PlanCard mission={waitingState()} now={0} plan={missionPlan()} waiting {...props} />);
const press = async (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

describe("PlanCard", () => {
  it("shows the goal, every task, and the later stages apart", () => {
    const plan = missionPlan();
    const { container } = card();
    screen.getByText(plan.words);
    expect(within(screen.getByRole("list", { name: "Done means" })).getAllByRole("listitem")).toHaveLength(plan.goal_checks.length);
    expect([...container.querySelectorAll("[data-task]")].map((row) => row.dataset.task).sort()).toEqual(
      plan.tasks.map((task) => task.task_id).sort(),
    );
    const later = screen.getByRole("region", { name: "Likely next stage" });
    const preview = plan.stages.filter((stage) => stage.preview).map((stage) => stage.stage);
    expect(later.querySelectorAll("[data-task]")).toHaveLength(plan.tasks.filter((task) => preview.includes(task.stage)).length);
    within(later).getByText("Likely next stage. Not part of what starts now; it may change.");
  });

  it("keeps the details of a later stage behind a button", () => {
    const { container } = card();
    const plan = missionPlan();
    const task = plan.tasks.find((one) => plan.stages.find((stage) => stage.stage === one.stage).preview);
    const row = container.querySelector(`[data-task="${task.task_id}"]`);
    expect(within(row).queryByText("Done when:")).toBeNull();
    fireEvent.click(within(row).getByRole("button", { name: "Details" }));
    within(row).getByText("Done when:");
  });

  it("lists the versions that the approval rests on, with short hashes", async () => {
    card();
    const { versions } = missionPlan();
    await press("What this plan rests on");
    screen.getByText(versions.planner);
    const [robot] = versions.packages;
    const value = screen.getByText(`Package of ${robot.robot_id}`).nextSibling.textContent;
    expect(value).toHaveLength(12);
    expect(robot.package_hash).toContain(value);
  });

  it("says what cannot be proved", () => {
    const { rerender } = card();
    screen.getByText("The plan lists nothing.");
    rerender(<PlanCard mission={waitingState()} plan={{ ...missionPlan(), cannot_prove: ["The weight of the box"] }} waiting />);
    screen.getByText("The weight of the box");
  });

  it("sends the approval with the version and the digest of this plan", async () => {
    card();
    fireEvent.change(screen.getByRole("textbox", { name: "Who stands at the physical stop?" }), { target: { value: "Ana" } });
    await press("Approve plan");
    const plan = missionPlan();
    expect(sent).toHaveLength(1);
    expect(sent[0].slice(0, 3)).toEqual(["approve", plan.plan_version, plan.digest]);
    expect(sent[0][3].watcherName).toBe("Ana");
  });

  it("starts the form again for another plan", async () => {
    const { rerender } = card();
    await press("Reject plan");
    await press("Reject plan");
    await waitFor(() => screen.getByText("Your decision is sent."));
    const next = { ...missionPlan(), plan_version: 2, digest: "sha256:other" };
    rerender(<PlanCard mission={waitingState()} plan={next} previous={missionPlan()} waiting />);
    screen.getByRole("button", { name: "Approve plan" });
    screen.getByText("What changed from plan 1");
  });

  it("is folded and has no decision when it is read-only", async () => {
    const { container } = card({ readOnly: true, waiting: false, mission: { ...missionStateAt(77), plan: missionPlan() } });
    expect(screen.queryByRole("button", { name: "Approve plan" })).toBeNull();
    expect(container.querySelector("[data-task]")).toBeNull();
    await press(/Plan 1/);
    expect(container.querySelectorAll("[data-task]")).toHaveLength(missionPlan().tasks.length);
    expect(screen.getAllByText("Done").length).toBeGreaterThan(0);
  });

  it("counts the hover time down from the last word of the gateway", () => {
    const fleet = fleetStatus();
    const drone = fleet.robots.find((robot) => robot.robot_id === "drone-01");
    drone.hover_left_s = { value: 100, from: "gateway", seen_at: 1000 };
    const { rerender } = card({ fleet, now: 1016 });
    screen.getByText(/can hover for 84 s more/);
    rerender(<PlanCard fleet={fleet} mission={waitingState()} now={2000} plan={missionPlan()} waiting />);
    screen.getByText(/can hover for 0 s more/);
  });

  it("names the robots of the plan that are under a stop", () => {
    const free = { "mule-01": { stop: "none" }, "drone-01": { stop: "none" } };
    card({ fleet: fleetStatus({ ...free, "rover-01": { stop: "confirmed" } }) });
    const line = screen.getByText(/^Under a stop now/).textContent;
    expect(line).toContain("rover-01");
    expect(line).not.toContain("mule-01");
  });

  it("does not name a stop from an old fleet status", () => {
    const fleet = fleetStatus({ "rover-01": { stop: "confirmed" } });
    card({ fleet, now: fleet.sent_at + 600 });
    expect(screen.queryByText(/Under a stop now/)).toBeNull();
    screen.getByText("The stops are not known now.");
  });

  it("says nothing about stops when every robot is free", () => {
    card({ fleet: fleetStatus(Object.fromEntries(["rover-01", "mule-01", "drone-01"].map((id) => [id, { stop: "none" }]))) });
    expect(screen.queryByText(/Under a stop now/)).toBeNull();
  });
});
