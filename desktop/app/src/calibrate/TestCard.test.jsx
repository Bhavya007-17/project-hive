// @vitest-environment jsdom
// Tests what a person can do on the card of one test: start, person step, held step, stop, and read the results.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { example, fleetStatus } from "../testing/fixtures.js";
import { TestCard } from "./TestCard.jsx";

const world = vi.hoisted(() => ({ holds: [], refuse: null }));

vi.mock("../api/gateway.js", () => ({
  postHold: async (robotId, body) => {
    if (world.refuse) throw world.refuse;
    world.holds.push({ robotId, ...body });
    return { accepted: true };
  },
  beaconHold: () => true,
}));
vi.mock("../stop/useStop.js", () => ({ onStop: () => () => {} }));
vi.mock("../fleet/fleetModel.js", () => ({ noteRefusal: () => {} }));
vi.mock("../fleet/StopRobotButton.jsx", () => ({ StopRobotButton: ({ robotId }) => <button type="button">Stop {robotId}</button> }));

const [, baseMotion, pickBox, placeOnMule] = example("onboarding", "test_plan--rover").tests;
const heldRun = example("onboarding", "onboarding_run--button-held");
const personRun = example("onboarding", "onboarding_run--waits-for-person");
const startRun = { ...heldRun, waits_for: "start_button", now: { test_id: "base_motion", step: 1 } };
const ready = fleetStatus({ "rover-01": { stop: "none" } }).robots.find((r) => r.robot_id === "rover-01");

let sent;
let answer;
const show = (props) => render(<TestCard name="Sam" results={[]} status={ready} {...props} />);
const click = (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));
const states = () => within(screen.getByRole("list", { name: "Steps" })).getAllByRole("listitem").map((li) => li.lastChild.textContent);

beforeEach(() => {
  world.holds = [];
  world.refuse = null;
  sent = [];
  answer = { status: 200, body: heldRun };
  setName("Sam");
  vi.stubGlobal("fetch", async (url, { method, body }) => {
    sent.push([method, String(url), checkPage(JSON.parse(body))]);
    return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": "application/json" } });
  });
});
afterEach(() => vi.unstubAllGlobals());

describe("what is always there", () => {
  it("shows the steps, what a failure costs, and a stop button for the robot under test", () => {
    show({ run: startRun, test: { ...baseMotion, robot_id: "mule-01", observer: "rover-01" } });
    expect(states()).toEqual(["Now", "Not run", "Not run"]);
    expect(screen.getByText("If it fails, the robot loses: Navigate to, Drive step.")).toBeTruthy();
    expect(screen.getByText("rover-01 measures.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Stop mule-01" })).toBeTruthy();
  });

  it("shows the robot's own values with their source while it is tested", () => {
    show({ run: heldRun, test: baseMotion });
    const group = screen.getByRole("group", { name: "The robot now" });
    expect(group.textContent).toMatch(/LinkOk.*gateway/);
    expect(group.textContent).toMatch(/ControlAgent.*gateway/);
  });

  it("says 'not reported' for a robot that the fleet status does not name yet", () => {
    show({ run: heldRun, test: baseMotion, status: null });
    expect(within(screen.getByRole("group", { name: "The robot now" })).getAllByText("not reported")).toHaveLength(3);
  });

  it("says why a deferred test waits, and offers no button for it", () => {
    show({ run: personRun, test: placeOnMule });
    expect(screen.getByText("Waits for mule-01.")).toBeTruthy();
    expect(screen.getAllByRole("button")).toHaveLength(1);
  });
});

describe("start", () => {
  it("sends the watcher and the operator's name", async () => {
    show({ run: startRun, test: baseMotion });
    fireEvent.change(screen.getByLabelText("Person at the physical stop"), { target: { value: "Leo" } });
    await click("Start test");
    expect(sent).toEqual([
      ["POST", "/api/composer/runs/c7/tests/base_motion", { schema: "hive.test_command/v1", command: "start", watcher: "Leo", by: "Sam" }],
    ]);
  });

  it("checks the names again with the name that goes on the request", async () => {
    setName("Leo");
    show({ run: startRun, test: baseMotion, name: null });
    fireEvent.change(screen.getByLabelText("Person at the physical stop"), { target: { value: "leo" } });
    await click("Start test");
    expect(sent).toEqual([]);
    expect(screen.getByRole("alert").textContent).toContain("must be somebody else than you");
  });

  it("is offered for the test at hand and for one that was broken off, never for others", () => {
    const start = () => screen.queryByRole("button", { name: "Start test" });
    const { unmount } = show({ run: startRun, test: pickBox });
    expect(start()).toBeNull();
    unmount();
    const stopped = { ...startRun, tests: [{ test_id: "pick_box", result: "stopped", says: "The button was released." }] };
    show({ run: stopped, test: pickBox });
    expect(start()).not.toBeNull();
  });

  it("is not offered while something else must happen first", () => {
    show({ run: { ...startRun, waits_for: "motion_lease" }, test: baseMotion });
    expect(screen.queryByRole("button", { name: "Start test" })).toBeNull();
  });
});

describe("person step", () => {
  it("answers Done for the step on screen", async () => {
    show({ run: personRun, test: pickBox });
    expect(screen.getByRole("heading", { name: "A person must do this" })).toBeTruthy();
    expect(screen.getAllByText("Put the light test box in front of the rover.")).toHaveLength(2);
    await click("Done");
    expect(sent[0]).toEqual([
      "POST",
      "/api/composer/runs/c7/tests/pick_box",
      { schema: "hive.test_command/v1", command: "done", step: 1, by: "Sam" },
    ]);
  });

  it("answers Can't after a warning about what it skips, and shows a refusal in place", async () => {
    answer = { status: 409, body: { schema: "hive.composer_refusal/v1", code: "wrong_state", says: "This step does not wait for you now." } };
    show({ run: personRun, test: pickBox });
    expect(screen.getByText("Can't skips this test and the tests that need it.")).toBeTruthy();
    await click("Can't");
    fireEvent.change(screen.getByLabelText("What stopped you?"), { target: { value: "No box here." } });
    await click("Send");
    expect(sent[0][2]).toMatchObject({ command: "cannot", step: 1 });
    expect(screen.getByRole("alert").textContent).toContain("This step does not wait for you now.");
  });

  it("is off while the Composer does not answer", () => {
    show({ run: personRun, test: pickBox, down: true });
    expect(screen.getByRole("button", { name: "Done" }).disabled).toBe(true);
  });
});

describe("held step", () => {
  const hold = () => screen.getByRole("button", { name: "Hold to move" });

  it("sends the held button to the robot under test, not to the Composer", async () => {
    vi.useFakeTimers();
    show({ run: heldRun, test: baseMotion });
    expect(states()).toEqual(["Done", "Now", "Not run"]);
    fireEvent.pointerDown(hold(), { button: 0, buttons: 1, pointerId: 1, isPrimary: true });
    await act(() => vi.advanceTimersByTimeAsync(10));
    fireEvent.pointerUp(hold(), { pointerId: 1 });
    await act(() => vi.advanceTimersByTimeAsync(10));
    expect(world.holds.map((h) => [h.robotId, h.button, h.pressed])).toEqual([
      ["rover-01", "c7-base_motion-1-2", true],
      ["rover-01", "c7-base_motion-1-2", false],
    ]);
    expect(sent).toEqual([]);
  });

  it("is off for a stopped robot, and while the Composer does not answer", () => {
    const { rerender } = show({ run: heldRun, test: baseMotion, status: { ...ready, stop: { ...ready.stop, value: "confirmed" } } });
    expect(hold().disabled).toBe(true);
    expect(screen.getByText("Stopped. Re-arm it first.")).toBeTruthy();
    rerender(<TestCard down name="Sam" results={[]} run={heldRun} status={ready} test={baseMotion} />);
    expect(hold().disabled).toBe(true);
    expect(screen.getByRole("button", { name: "Stop rover-01" }).disabled).toBe(false);
  });

  it("is not offered while the run waits for something else", () => {
    show({ run: { ...heldRun, waits_for: "rearm" }, test: baseMotion });
    expect(screen.queryByRole("button", { name: "Hold to move" })).toBeNull();
  });

  it("does not carry a refusal over to the next step", async () => {
    world.refuse = new Error("The robot is stopped.");
    const { rerender } = show({ run: heldRun, test: baseMotion });
    await act(async () => fireEvent.pointerDown(screen.getByRole("button", { name: "Hold to move" }), { button: 0, pointerId: 1 }));
    expect(screen.getByRole("alert")).toBeTruthy();
    const next = { ...heldRun, now: { ...heldRun.now, step: 3, hold_button: "c7-base_motion-1-3" } };
    rerender(<TestCard name="Sam" results={[]} run={next} status={ready} test={baseMotion} />);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("is gone when the run is suspended", () => {
    show({ run: { ...heldRun, state: "suspended" }, test: baseMotion });
    expect(screen.queryByRole("button", { name: "Hold to move" })).toBeNull();
  });
});

it("shows the newest try, and the earlier ones on demand", async () => {
  const failed = example("onboarding", "test_result--pick-failed");
  const run = { ...personRun, now: undefined, waits_for: undefined, tests: [{ test_id: "pick_box", result: "passed" }] };
  show({ run, test: pickBox, results: [failed, { ...failed, try: 2, result: "passed", says: undefined, step: undefined }] });
  expect(screen.getByRole("heading", { name: "Pick box, try 2" })).toBeTruthy();
  expect(screen.queryByRole("heading", { name: "Pick box, try 1" })).toBeNull();
  await click(/Earlier tries/);
  expect(screen.getByRole("heading", { name: "Pick box, try 1" })).toBeTruthy();
  // The newest try counts, so the failed one takes nothing away any more.
  expect(screen.queryByText(/The robot loses/)).toBeNull();
});
