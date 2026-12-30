// @vitest-environment jsdom
// Tests who may hand a robot back to its agent, and that the gateway's answer is what counts.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { RequestError } from "../api/request.js";
import { setName } from "../api/session.js";
import { fleetStatus } from "../testing/fixtures.js";
import { HandBack } from "./HandBack.jsx";

const world = vi.hoisted(() => ({ asked: [], answer: null, refusals: [] }));

vi.mock("../api/gateway.js", () => ({
  handBack: async (robotId) => {
    world.asked.push(robotId);
    if (world.answer) throw world.answer;
    return { accepted: true };
  },
}));
vi.mock("../fleet/fleetModel.js", () => ({ noteRefusal: (robotId, error) => world.refusals.push([robotId, error.code]) }));

function status(mode, by) {
  const robot = fleetStatus({ "drone-01": { mode } }).robots.find((r) => r.robot_id === "drone-01");
  if (by) robot.mode_by = { value: by, from: "gateway", seen_at: robot.mode.seen_at };
  return robot;
}
const button = () => screen.getByRole("button", { name: "Hand back to the agent" });
const press = () => act(async () => fireEvent.click(button()));

beforeEach(() => {
  Object.assign(world, { asked: [], answer: null, refusals: [] });
  setName("Sam");
});

describe("who may hand back", () => {
  it("the person who drives", async () => {
    render(<HandBack robotId="drone-01" status={status("manual", "Sam")} />);
    await press();
    expect(world.asked).toEqual(["drone-01"]);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("anybody after the pilot, with the line about letting go", async () => {
    render(<HandBack robotId="drone-01" status={status("pilot")} />);
    expect(screen.getByText("Press this only after the pilot has let go.")).toBeTruthy();
    await press();
    expect(world.asked).toEqual(["drone-01"]);
  });

  it.each([
    ["another driver", () => status("manual", "Kim"), "Only Kim can hand it back."],
    ["a driver without a name", () => status("manual"), "The name of the driver is not reported."],
    ["the agent", () => status("agent"), "The agent may drive this robot already."],
    ["a calibration run", () => status("test"), "A calibration run has control"],
    ["no status", () => null, "The robot's mode is not reported."],
  ])("not with %s", async (_, make, reason) => {
    render(<HandBack robotId="drone-01" status={make()} />);
    expect(button().disabled).toBe(true);
    expect(screen.getByText(reason)).toBeTruthy();
    expect(screen.queryByText("Press this only after the pilot has let go.")).toBeNull();
    await press();
    expect(world.asked).toEqual([]);
  });

  it("not with a mode the app does not know", () => {
    render(<HandBack robotId="drone-01" status={status("unknown")} />);
    expect(button().disabled).toBe(true);
  });
});

describe("the answer", () => {
  it("a refusal is shown beside the button and noted for the robot", async () => {
    world.answer = new RequestError({ kind: "refused", status: 409, service: "drone-01", code: "wrong_mode", words: "The pilot still flies." });
    render(<HandBack robotId="drone-01" status={status("pilot")} />);
    await press();
    expect(screen.getByRole("alert").textContent).toContain("The pilot still flies.");
    expect(world.refusals).toEqual([["drone-01", "wrong_mode"]]);
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("a gateway that does not answer is shown, but is no refusal of the robot", async () => {
    world.answer = new RequestError({ kind: "down", service: "drone-01", words: "The gateway of drone-01 does not answer." });
    render(<HandBack robotId="drone-01" status={status("manual", "Sam")} />);
    await press();
    expect(screen.getByRole("alert").textContent).toContain("does not answer");
    expect(world.refusals).toEqual([]);
  });
});
