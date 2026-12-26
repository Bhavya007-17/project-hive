// The three gateways: a stop always works, a re-arm has its rules, and a button works only while it is held.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { example, fleetStatus } from "../src/testing/fixtures.js";
import { createFleetState } from "./fleetState.mjs";
import { createGateways } from "./gateways.mjs";
import { checkPage } from "./pages.mjs";

const params = example("gateway", "flight_settings--read");
let fleet;
let gateways;
let suspended;
let notes;
let testButton;
let testHeld;
let presses;

beforeEach(() => {
  vi.useFakeTimers();
  fleet = createFleetState({ sample: fleetStatus(), now: () => 1000 });
  for (const id of ["rover-01", "mule-01", "drone-01"]) fleet.set(id, { stop: "none", stop_cause: null, e_stop: "off", link: "ok", mode: "agent" });
  suspended = [];
  notes = [];
  testHeld = [];
  presses = 0;
  testButton = undefined;
  gateways = createGateways({
    fleet, params, speed: 10,
    script: { accept: () => null },
    mission: { suspend: (about) => suspended.push(about), note: (event, words, more) => notes.push({ event, words, ...more }) },
    buttons: () => ["drive_forward", "drive_back"],
    calibration: { robot: "rover-01", button: () => testButton, hold: (pressed) => testHeld.push(pressed) },
  });
});
afterEach(() => gateways.close());

const value = (id, key) => fleet.get(id).values[key];

function send(method, path, body, page) {
  if (page) checkPage(body, page);
  const answer = gateways.handle({ method, path: `/api/gw/${path}`, body });
  if (answer?.body?.schema) checkPage(answer.body);
  return answer;
}
const stop = (id, more = {}) => send("POST", `${id}/stop`, { schema: "hive.stop_request/v1", stop_id: "stop-1", by: "Sam", ...more }, "hive.stop_request/v1");
const rearm = (id, more = {}) => {
  presses += 1;
  const latch_epoch = value(id, "latch_epoch");
  const body = { schema: "hive.rearm_request/v1", rearm_id: `r${presses}`, by: "Sam", latch_epoch, looked_at_robot: false, ...more };
  return send("POST", `${id}/rearm`, body, "hive.rearm_request/v1");
};
const hold = (id, more = {}) => {
  const body = { schema: "hive.manual_hold/v1", hold_id: "h1", by: "Sam", button: "drive_forward", pressed: true, ...more };
  return send("POST", `${id}/manual`, body, "hive.manual_hold/v1");
};
const codes = (answer) => answer.body.refused.map((r) => r.code);

describe("stop", () => {
  it("answers 202 at once, and says a little later that the robot stands", () => {
    const epoch = value("rover-01", "latch_epoch");
    const answer = stop("rover-01", { cause: "robot_stop" });
    expect(answer).toMatchObject({ status: 202, body: { stop_id: "stop-1", latch_epoch: epoch + 1 } });
    expect(value("rover-01", "stop")).toBe("stopping");
    vi.advanceTimersByTime(399);
    expect(value("rover-01", "stop")).toBe("stopping");
    vi.advanceTimersByTime(1);
    expect(value("rover-01", "stop")).toBe("confirmed");
    expect(suspended).toMatchObject([{ cause: "robot_stop", robotId: "rover-01", name: "Sam" }]);
  });

  it("does not count the same stop twice", () => {
    const first = stop("rover-01");
    expect(stop("rover-01")).toEqual(first);
    expect(suspended).toHaveLength(1);
  });

  it("lets a drone in the air hover first and land when its time is over", () => {
    fleet.get("drone-01").flying = true;
    stop("drone-01");
    vi.advanceTimersByTime(400);
    expect(value("drone-01", "stop")).toBe("holding");
    expect(value("drone-01", "hover_left_s")).toBe(120);
    vi.advanceTimersByTime(3000);
    expect(value("drone-01", "hover_left_s")).toBe(90);
    expect(codes(rearm("drone-01"))).toEqual(["drone_in_air"]);
    vi.advanceTimersByTime(9000);
    expect(value("drone-01", "stop")).toBe("confirmed");
    expect(value("drone-01", "hover_left_s")).toBeUndefined();
    expect(rearm("drone-01").body.accepted).toBe(true);
  });

  it("lands a drone at once with Drone down", () => {
    fleet.get("drone-01").flying = true;
    stop("drone-01", { cause: "drone_down" });
    vi.advanceTimersByTime(400);
    expect(value("drone-01", "stop")).toBe("confirmed");
  });
});

describe("re-arm", () => {
  it("opens the latch, and Resume stays closed until then", () => {
    stop("rover-01");
    vi.advanceTimersByTime(400);
    expect(gateways.notReady(["rover-01", "mule-01"])).toEqual(["Re-arm rover-01 first."]);
    expect(rearm("rover-01")).toMatchObject({ status: 200, body: { accepted: true } });
    expect(value("rover-01", "stop")).toBe("none");
    expect(gateways.notReady(["rover-01", "mule-01"])).toEqual([]);
    expect(notes.map((note) => note.event)).toEqual(["stop_seen", "rearm_seen"]);
  });

  it("refuses with every reason that is true, in words", () => {
    stop("rover-01");
    fleet.set("rover-01", { link: "lost", e_stop: "on" });
    const answer = rearm("rover-01");
    expect(answer.status).toBe(409);
    expect(codes(answer)).toEqual(["link_not_ok", "physical_stop_pressed", "robot_moving"]);
    expect(answer.body.refused.every((r) => r.text.endsWith("."))).toBe(true);
  });

  it("refuses a person who has not seen the newest stop", () => {
    const seen = value("rover-01", "latch_epoch");
    stop("rover-01");
    vi.advanceTimersByTime(400);
    expect(codes(rearm("rover-01", { latch_epoch: seen }))).toEqual(["latch_changed"]);
  });

  it("asks the person to look when the robot does not report its physical stop", () => {
    fleet.set("drone-01", { e_stop: "unknown" });
    stop("drone-01");
    vi.advanceTimersByTime(400);
    expect(codes(rearm("drone-01"))).toEqual(["physical_stop_unknown"]);
    expect(rearm("drone-01", { looked_at_robot: true }).body.accepted).toBe(true);
  });
});

describe("driving by hand", () => {
  it("takes the robot, suspends the mission once, and waits to be handed back", () => {
    expect(hold("rover-01").body.accepted).toBe(true);
    hold("rover-01");
    expect(value("rover-01", "mode")).toBe("manual");
    expect(value("rover-01", "mode_by")).toBe("Sam");
    expect(suspended).toMatchObject([{ cause: "manual", robotId: "rover-01" }]);
    expect(gateways.notReady(["rover-01"])).toEqual(["Hand rover-01 back first."]);
    hold("rover-01", { pressed: false });
    expect(send("PUT", "rover-01/mode", { schema: "hive.mode_request/v1", mode: "agent", by: "Sam" }, "hive.mode_request/v1").body.accepted).toBe(true);
    expect(value("rover-01", "mode")).toBe("agent");
    expect(gateways.notReady(["rover-01"])).toEqual([]);
    expect(notes.at(-1).event).toBe("handed_back");
  });

  it("ends a press that goes silent for half a second", () => {
    hold("rover-01");
    vi.advanceTimersByTime(400);
    expect(hold("rover-01").body.accepted).toBe(true);
    vi.advanceTimersByTime(499);
    expect(hold("rover-01").body.accepted).toBe(true);
    vi.advanceTimersByTime(500);
    expect(codes(hold("rover-01"))).toEqual(["id_used"]);
    expect(hold("rover-01", { hold_id: "h2" }).body.accepted).toBe(true);
  });

  it("ends the press with a stop", () => {
    hold("rover-01");
    stop("rover-01");
    expect(codes(hold("rover-01"))).toEqual(["id_used"]);
    expect(codes(hold("rover-01", { hold_id: "h2" }))).toEqual(["latched"]);
  });

  it("does not take a second person, a button without a passed test, or a robot that the pilot flies", () => {
    hold("rover-01");
    expect(codes(hold("rover-01", { hold_id: "h2", by: "Kim" }))).toEqual(["held_by_other"]);
    expect(codes(hold("mule-01", { hold_id: "h3", button: "lift" }))).toEqual(["button_locked"]);
    fleet.set("drone-01", { mode: "pilot" });
    expect(codes(hold("drone-01", { hold_id: "h4" }))).toEqual(["wrong_mode"]);
  });

  it("gives the held button of a calibration to the calibration, without a suspend", () => {
    testButton = "c7-base_motion-1-2";
    expect(hold("rover-01", { button: testButton }).body.accepted).toBe(true);
    const button = testButton;
    testButton = undefined; // the step is done while the button is still down
    expect(hold("rover-01", { button }).body.accepted).toBe(true);
    vi.advanceTimersByTime(500);
    expect(testHeld).toEqual([true, true, false]);
    expect(suspended).toEqual([]);
    expect(value("rover-01", "mode")).toBe("agent");
  });
});

it("gives the flight settings of the drone, and knows no other robot or address", () => {
  expect(send("GET", "drone-01/params")).toEqual({ status: 200, body: params });
  expect(send("GET", "rover-01/params")).toBeNull();
  expect(send("POST", "arm-01/stop", {})).toBeNull();
  expect(send("POST", "rover-01/other", {})).toBeNull();
});
