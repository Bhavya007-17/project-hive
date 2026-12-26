// The fleet service: what the played gateway lines do to the status of the three robots.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { fleetStatus } from "../src/testing/fixtures.js";
import { createFleetState } from "./fleetState.mjs";
import { checkPage } from "./pages.mjs";
import { loadScript } from "./script.mjs";

let clock;
let fleet;
let onChange;
const robot = (id) => fleet.status().robots.find((r) => r.robot_id === id);

function state(robotId, change = {}) {
  const drone = robotId === "drone-01" && { drone: { landed_state: "on_ground", ...change.drone } };
  const body = { robot_id: robotId, link: { state: "ok", age_s: 0.1 }, stop_state: "none", latched: false, latch_epoch: 20, e_stop: "off", mode: "agent" };
  return { schema: "hive.gateway_state/v1", carrier: "/hive/x/gateway/state", body: { ...body, ...change, ...drone } };
}

const answered = (robotId, act, body) => ({
  schema: `hive.${act === "stop" ? "stop" : "gateway"}_answer/v1`, carrier: `POST /api/gw/${robotId}/${act}`, body: { accepted: true, ...body },
});

beforeEach(() => {
  clock = 1000;
  onChange = vi.fn();
  fleet = createFleetState({ sample: fleetStatus(), now: () => clock, onChange });
});

it("answers GET /api/fleet with the shared page, and nothing else", () => {
  const { status, body } = fleet.handle({ method: "GET", path: "/api/fleet" });
  expect(status).toBe(200);
  checkPage(body);
  expect(body.sent_at).toBe(1000);
  expect(body.robots.map((r) => r.robot_id)).toEqual(["rover-01", "mule-01", "drone-01"]);
  expect(fleet.handle({ method: "POST", path: "/api/fleet" })).toBeNull();
  expect(fleet.handle({ method: "GET", path: "/api/fleet/x" })).toBeNull();
});

it("puts every robot on the clock of the simulation, so that the app marks each screen", () => {
  expect(fleet.status().robots.map((r) => r.clock.value)).toEqual(["sim", "sim", "sim"]);
});

describe("a gateway state", () => {
  it("replaces what is known and tells the watcher", () => {
    clock = 1010;
    fleet.apply(state("mule-01", { battery_v: 23.5, link: { state: "amber", age_s: 1.2 } }));
    expect(robot("mule-01")).toMatchObject({
      link: { value: "amber", from: "gateway", seen_at: 1010 },
      stop: { value: "none" },
      battery_v: { value: 23.5 },
      rearm_blocked: ["link_not_ok"],
    });
    expect(robot("mule-01").stop_cause).toBeUndefined();
    expect(onChange).toHaveBeenCalled();
  });

  it("says why a robot may not be re-armed", () => {
    fleet.apply(state("mule-01", { e_stop: "on", latched: true, cause: "physical_stop", stop_state: "stopping" }));
    fleet.apply(state("drone-01", { latched: true, cause: "stop_all", stop_state: "stopping", drone: { landed_state: "in_air", hover_left_s: 90 } }));
    expect(robot("mule-01")).toMatchObject({ rearm_blocked: ["physical_stop_pressed", "robot_moving"], stop_cause: { value: "physical_stop" } });
    expect(robot("drone-01")).toMatchObject({ rearm_blocked: ["drone_in_air"], hover_left_s: { value: 90 } });
    checkPage(fleet.status());
  });
});

describe("the latch", () => {
  it("closes with the answer to a stop and opens with the answer to a re-arm", () => {
    fleet.apply(state("rover-01"));
    fleet.apply(answered("rover-01", "stop", { latch_epoch: 21 }), { stopCause: "robot_stop" });
    expect(robot("rover-01")).toMatchObject({ stop: { value: "stopping" }, stop_cause: { value: "robot_stop" }, latch_epoch: { value: 21 } });
    expect(fleet.latched("rover-01")).toBe(true);
    fleet.apply(answered("rover-01", "rearm", { latch_epoch: 22 }));
    expect(robot("rover-01")).toMatchObject({ stop: { value: "none" }, latch_epoch: { value: 22 } });
    expect(fleet.latched("rover-01")).toBe(false);
  });

  it("stays as it is when the re-arm was refused", () => {
    fleet.apply(state("rover-01", { latched: true, cause: "robot_stop", stop_state: "confirmed" }));
    fleet.apply(answered("rover-01", "rearm", { accepted: false, latch_epoch: 20 }));
    expect(fleet.latched("rover-01")).toBe(true);
  });

  it("does not close again because of a line that is older than the re-arm", () => {
    fleet.apply(answered("rover-01", "rearm", { latch_epoch: 22 }));
    fleet.apply(state("rover-01", { latch_epoch: 21, latched: true, cause: "robot_stop", stop_state: "confirmed" }));
    expect(robot("rover-01")).toMatchObject({ stop: { value: "none" }, latch_epoch: { value: 22 } });
  });

  it("keeps its number ahead of the script after a stop outside it", () => {
    fleet.apply(state("rover-01"));
    fleet.turn("rover-01", { stop: "confirmed", stop_cause: "robot_stop" });
    fleet.turn("rover-01", { stop: "none", stop_cause: null });
    expect(robot("rover-01").latch_epoch.value).toBe(22);
    fleet.apply(state("rover-01", { latch_epoch: 21 }));
    expect(robot("rover-01").latch_epoch.value).toBe(23);
  });

  it("leaves a robot alone that a person stopped outside the script", () => {
    fleet.apply(state("rover-01"));
    fleet.get("rover-01").free = true;
    fleet.turn("rover-01", { stop: "confirmed", stop_cause: "robot_stop" });
    fleet.apply(state("rover-01", { latch_epoch: 25 }));
    expect(robot("rover-01")).toMatchObject({ stop: { value: "confirmed" }, latch_epoch: { value: 21 } });
  });
});

it("counts how long a model has been silent, until it answers again", () => {
  const beat = (model_state) => ({ schema: "hive.heartbeat/v1", carrier: "nats", body: { robot_id: "rover-01", model_state, at: clock } });
  fleet.apply(beat("ok"));
  expect(robot("rover-01").thinking_s).toBeUndefined();
  fleet.apply(beat("silent"));
  clock += 12;
  fleet.apply(beat("silent"));
  expect(robot("rover-01").thinking_s).toMatchObject({ value: 12, from: "agent" });
  fleet.apply(beat("ok"));
  expect(robot("rover-01").thinking_s).toBeUndefined();
});

it("fits its page after every line of the good mission", () => {
  let t = 0;
  const { lines, epoch } = loadScript();
  const whole = createFleetState({ sample: fleetStatus(), now: () => epoch + t });
  for (const line of lines) {
    ({ t } = line);
    whole.apply(line);
    checkPage(whole.status());
  }
  expect(whole.status().robots.map((r) => [r.robot_id, r.stop.value, r.latch_epoch.value])).toEqual([
    ["rover-01", "none", 13],
    ["mule-01", "none", 9],
    ["drone-01", "none", 8],
  ]);
});
