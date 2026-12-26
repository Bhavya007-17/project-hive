// Tests when a hand-drive button works and why not, the keys, the groups and the texts, with the packages of the shared examples.
import { describe, expect, it } from "vitest";
import { example, fleetStatus } from "../testing/fixtures.js";
import { KEYS, controlForKey, controlState, fixedValues, groupControls, plainKey, releaseText } from "./controls.js";

const pack = (robotId) => example("package", `package--${robotId}`);

function ready({ robotId = "rover-01", controlId = "drive_forward", by, ...fields } = {}) {
  const status = fleetStatus({ [robotId]: { stop: "none", ...fields } }).robots.find((r) => r.robot_id === robotId);
  if (by) status.mode_by = { value: by, from: "gateway", seen_at: status.mode.seen_at };
  const pkg = pack(robotId);
  const control = pkg.remote_control.controls.find((c) => c.id === controlId);
  control.passed = true;
  return { control, pkg, status, held: null, name: "Sam" };
}
const reasonOf = (input) => {
  const { enabled, reason } = controlState(input);
  expect(enabled).toBe(reason === null);
  return reason;
};

describe("controlState", () => {
  it("is free for a robot of its agent, with no stop, a good link and a passed test", () => {
    expect(controlState(ready())).toEqual({ enabled: true, reason: null });
    expect(reasonOf(ready({ link: "amber" }))).toBeNull();
    expect(reasonOf(ready({ mode: "manual", by: "Sam" }))).toBeNull();
  });

  const NOT_LOADED = "The robot's button list is not loaded.";
  it.each([
    ["no package", (i) => (i.pkg = null), NOT_LOADED],
    ["no fleet status", (i) => (i.status = null), NOT_LOADED],
    ["the package of another robot", (i) => (i.pkg = pack("mule-01")), NOT_LOADED],
    [
      "a gap that blocks all motion",
      (i) => i.pkg.gaps.push({ blocks: "all_motion", text: "The wheel test failed." }),
      "A setting of the robot is unsafe: The wheel test failed.",
    ],
    ["a gap that blocks skills only", (i) => i.pkg.gaps.push({ blocks: "skills", text: "No gripper." }), null],
    ["a gap that blocks nothing", (i) => i.pkg.gaps.push({ blocks: "nothing", text: "No battery reading." }), null],
    ["a slow test that did not pass", (i) => (i.control.passed = false), "Its slow test has not passed yet."],
  ])("%s", (_, change, reason) => {
    const input = ready();
    change(input);
    expect(reasonOf(input)).toBe(reason);
  });

  it.each([
    [{ mode: "pilot" }, "Safety pilot has control"],
    [{ mode: "test" }, "A calibration run has control"],
    [{ mode: "manual", by: "Kim" }, "Kim drives this robot"],
    [{ stop: "stopping" }, "Stopped. Re-arm it first."],
    [{ stop: "confirmed" }, "Stopped. Re-arm it first."],
    [{ stop: "holding" }, "Stopped. Re-arm it first."],
    [{ stop: "not_held" }, "Stopped. Re-arm it first."],
    [{ mode: "unknown" }, "The app does not know who controls the robot."],
    [{ stop: "unknown" }, "The app does not know whether the robot is stopped."],
  ])("the status %o", (fields, reason) => {
    expect(reasonOf(ready(fields))).toBe(reason);
  });

  it("a lost link, a link that is back and an unknown link all keep the button off, with a text", () => {
    for (const link of ["lost", "back", "unknown"]) expect(reasonOf(ready({ link }))).toMatch(/\w/);
  });

  it("a value that is not reported never counts as fine", () => {
    for (const field of ["mode", "stop", "link"]) {
      const input = ready();
      delete input.status[field];
      expect(reasonOf(input)).toMatch(/\w/);
    }
  });

  it("the first match of the table is shown", () => {
    const input = ready({ mode: "pilot", stop: "confirmed", link: "lost" });
    input.control.passed = false;
    expect(reasonOf(input)).toBe("Safety pilot has control");
    input.status.mode.value = "agent";
    expect(reasonOf(input)).toBe("Stopped. Re-arm it first.");
  });
});

describe("keys", () => {
  const rover = pack("rover-01").remote_control.controls;
  const drone = pack("drone-01").remote_control.controls;

  it.each([
    ["w", "drive_forward", "fly_forward"],
    ["ArrowUp", "drive_forward", "fly_forward"],
    ["s", "drive_back", "fly_back"],
    ["ArrowDown", "drive_back", "fly_back"],
    ["a", "turn_left", "fly_left"],
    ["ArrowLeft", "turn_left", "fly_left"],
    ["d", "turn_right", "fly_right"],
    ["ArrowRight", "turn_right", "fly_right"],
  ])("%s drives the rover with %s and the drone with %s", (key, onRover, onDrone) => {
    expect(controlForKey(rover, key)).toBe(onRover);
    expect(controlForKey(drone, key)).toBe(onDrone);
  });

  it("covers every key of the table above and no other", () => {
    expect(Object.keys(KEYS).sort()).toEqual(["ArrowDown", "ArrowLeft", "ArrowRight", "ArrowUp", "a", "d", "s", "w"]);
    for (const key of ["q", "Enter", "Escape", " ", "toString", "constructor", undefined]) expect(controlForKey(rover, key)).toBeNull();
  });

  it("means the same key with Shift or Caps Lock", () => {
    expect(controlForKey(rover, "W")).toBe("drive_forward");
    expect(plainKey("W")).toBe(plainKey("w"));
    expect(plainKey("ArrowUp")).toBe("ArrowUp");
  });

  it("does nothing on a robot without these buttons", () => {
    expect(controlForKey([{ id: "gripper_open" }], "w")).toBeNull();
    expect(controlForKey(undefined, "w")).toBeNull();
  });
});

describe("groups", () => {
  const ids = (robotId) =>
    Object.fromEntries(Object.entries(groupControls(pack(robotId).remote_control.controls)).map(([k, list]) => [k, list.map((c) => c.id)]));

  it("sorts the rover, the mule and the drone by the start of the id, and drops no button", () => {
    const rover = ids("rover-01");
    expect(rover.drive.sort()).toEqual(["drive_back", "drive_forward", "turn_left", "turn_right"]);
    expect(rover.arm).toHaveLength(8);
    expect(rover.gripper.sort()).toEqual(["gripper_close", "gripper_open"]);
    expect(rover.height).toEqual([]);

    const drone = ids("drone-01");
    expect(drone.drive.sort()).toEqual(["fly_back", "fly_forward", "fly_left", "fly_right"]);
    expect(drone.height.sort()).toEqual(["fly_down", "fly_up", "land", "take_off"]);

    for (const robotId of ["rover-01", "mule-01", "drone-01"]) {
      const all = Object.values(ids(robotId)).flat();
      expect(all.sort()).toEqual(pack(robotId).remote_control.controls.map((c) => c.id).sort());
      expect(ids(robotId).other).toEqual([]);
    }
  });

  it("puts an id it does not know under other", () => {
    expect(groupControls([{ id: "horn" }]).other).toEqual([{ id: "horn" }]);
    expect(groupControls(undefined).drive).toEqual([]);
  });
});

describe("texts", () => {
  it("writes the fixed values with their unit, and angles in degrees", () => {
    expect(fixedValues({ values: [{ field: "v", value: 0.1, unit: "m/s" }] })).toBe("0.1 m/s");
    expect(fixedValues({ values: [{ field: "w", value: 0.3, unit: "rad/s" }] })).toBe("17.2°/s");
    expect(fixedValues({ values: [{ field: "j", value: 0.0873, unit: "rad" }] })).toBe("5.0°");
    expect(fixedValues({})).toBe("");
  });

  it("says what happens on release", () => {
    expect(releaseText({ on_release: "zero_speed" })).toBe("On release: speed goes to zero");
    expect(releaseText({ on_release: "hold_place" })).toBe("On release: holds its place");
    expect(releaseText({ on_release: "nothing" })).toBe("On release: goes on to the end of this step");
  });
});
