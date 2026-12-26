// @vitest-environment jsdom
// Tests the calibration screen: which test is shown, what the run waits for, going on after a stop, and a Composer that is down.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { means } from "../api/words.js";
import { example, fleetStatus } from "../testing/fixtures.js";
import { CalibrationPage } from "./CalibrationPage.jsx";

vi.mock("../api/gateway.js", () => ({ postHold: async () => ({ accepted: true }), beaconHold: () => true }));
vi.mock("../stop/useStop.js", () => ({ onStop: () => () => {} }));
vi.mock("../fleet/fleetModel.js", () => ({ noteRefusal: () => {} }));
vi.mock("../fleet/StopRobotButton.jsx", () => ({ StopRobotButton: ({ robotId }) => <button type="button">Stop {robotId}</button> }));

const plan = example("onboarding", "test_plan--rover");
const heldRun = example("onboarding", "onboarding_run--button-held");
const personRun = example("onboarding", "onboarding_run--waits-for-person");
const { now: _now, ...idle } = heldRun;

let planAnswer;
let posted;

beforeEach(() => {
  setName("Sam");
  posted = [];
  planAnswer = { status: 200, body: plan };
  vi.stubGlobal("fetch", async (url, { method, body }) => {
    if (method === "POST") posted.push([String(url), checkPage(JSON.parse(body))]);
    const { status, body: said } = method === "POST" ? { status: 200, body: heldRun } : planAnswer;
    return new Response(JSON.stringify(said), { status, headers: { "content-type": "application/json" } });
  });
  setSlices({ fleet: fleetStatus({ "rover-01": { stop: "none" } }), results: { c7: [example("onboarding", "test_result--base-motion")] } });
});
afterEach(() => vi.unstubAllGlobals());

const card = (name) => screen.findByRole("heading", { name, level: 3 });
const row = (name) => screen.getByRole("button", { name: new RegExp(`^${name}`) });
const composerDown = () => act(async () => setSlices({ conn: { ...getStore().conn, composer: { up: false, since: 100 } } }));

describe("which test is shown", () => {
  it("opens the test at hand", async () => {
    render(<CalibrationPage run={heldRun} />);
    expect(await card("Base motion")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Hold to move" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Base motion, try 1" })).toBeTruthy();
  });

  it("shows another test on a click, with a way back", async () => {
    render(<CalibrationPage run={heldRun} />);
    await card("Base motion");
    fireEvent.click(row("Pick box"));
    expect(await card("Pick box")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Back to the test at hand: Base motion" }));
    expect(await card("Base motion")).toBeTruthy();
  });

  it("goes to the next test when the run does, also after a click", async () => {
    const { rerender } = render(<CalibrationPage run={heldRun} />);
    await card("Base motion");
    fireEvent.click(row("Streams"));
    await card("Streams");
    rerender(<CalibrationPage run={{ ...personRun, plan_hash: undefined }} />);
    expect(await card("Pick box")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Done" })).toBeTruthy();
  });

  it("opens the first test without a result when none is at hand", async () => {
    render(<CalibrationPage run={{ ...idle, state: "ready" }} />);
    expect(await card("Base motion")).toBeTruthy();
  });
});

describe("what the run waits for", () => {
  it("says that a mission has the right to move", async () => {
    render(<CalibrationPage run={{ ...idle, waits_for: "motion_lease" }} />);
    expect(screen.getByText("A mission has the right to move. The test starts when it is free.")).toBeTruthy();
    await card("Base motion");
  });

  it("leads to the Fleet tab for a re-arm of the robot under test", async () => {
    const tests = plan.tests.map((test) => ({ ...test, robot_id: "mule-01" }));
    planAnswer.body = { ...plan, tests };
    render(<CalibrationPage run={{ ...heldRun, now: { test_id: "base_motion", step: 2 }, waits_for: "rearm" }} />);
    await card("Base motion");
    expect(screen.getByRole("link", { name: "Re-arm mule-01 on the Fleet tab" }).getAttribute("href")).toBe("#/fleet/mule-01");
  });

  it.each(["robot_join", "unknown_command_sender", "unsafe_setting"])("explains %s with the words of the list and of the run", async (reason) => {
    render(<CalibrationPage run={{ ...idle, waits_for: reason, says: "Look at /cmd_vel." }} />);
    expect(screen.getByText(means("onboarding:wait_reason", reason))).toBeTruthy();
    expect(screen.getByText("Look at /cmd_vel.")).toBeTruthy();
    await card("Base motion");
  });

  it("leads to the robot under test after a stop too", async () => {
    planAnswer.body = { ...plan, tests: plan.tests.map((test) => ({ ...test, robot_id: "mule-01" })) };
    render(<CalibrationPage run={{ ...heldRun, state: "suspended" }} />);
    await card("Base motion");
    expect(screen.getByRole("link", { name: "Re-arm mule-01 on the Fleet tab" })).toBeTruthy();
  });

  it("goes on after a stop only when a person says so", async () => {
    render(<CalibrationPage run={{ ...heldRun, state: "suspended", says: "rover-01 was stopped." }} />);
    await card("Base motion");
    expect(screen.getByText("rover-01 was stopped.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Hold to move" })).toBeNull();
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Go on" })));
    expect(posted).toEqual([["/api/composer/runs/c7/commands", { schema: "hive.run_command/v1", command: "resume", by: "Sam" }]]);
  });
});

describe("when something does not answer", () => {
  it("keeps the tests on screen, turns the buttons off, and says that the robot holds", async () => {
    render(<CalibrationPage run={heldRun} />);
    await card("Base motion");
    await composerDown();
    expect(screen.getByText("The Composer does not answer.")).toBeTruthy();
    expect(screen.getAllByText("The robot holds. The gateway stops a held button by itself.").length).toBeGreaterThan(0);
    expect(row("Pick box")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Hold to move" }).disabled).toBe(true);
  });

  it("shows the words of a refused plan and loads it again", async () => {
    planAnswer = { status: 404, body: { schema: "hive.composer_refusal/v1", code: "unknown_id", says: "This run has no plan yet." } };
    render(<CalibrationPage run={heldRun} />);
    expect((await screen.findByRole("alert")).textContent).toContain("This run has no plan yet.");
    planAnswer = { status: 200, body: plan };
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Load again" })));
    expect(await card("Base motion")).toBeTruthy();
  });

  it("never draws the plan of another run", async () => {
    planAnswer.body = { ...plan, run_id: "c6" };
    render(<CalibrationPage run={heldRun} />);
    await act(async () => {});
    expect(screen.queryByRole("navigation", { name: "Tests" })).toBeNull();
  });
});
