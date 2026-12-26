// Tests the words, states, values and decisions of the calibration screens.
import { describe, expect, it } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { means, values } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import {
  capWords,
  finalDecision,
  holdProblem,
  limitChanges,
  limitText,
  newestCalibration,
  partnersOf,
  plainName,
  progress,
  skillNames,
  startProblem,
  stateChip,
  stepState,
  stepWords,
  testSays,
  testState,
  tierGroups,
  triesOf,
  valueBefore,
  valueText,
} from "./calibrateModel.js";

const plan = example("onboarding", "test_plan--rover");
const waiting = example("onboarding", "onboarding_run--waits-for-person");
const held = example("onboarding", "onboarding_run--button-held");
const pkg = example("package", "package--rover-01");
const calibration = example("onboarding", "calibration--rover");
const [streams, baseMotion, pickBox, placeOnMule] = plan.tests;

describe("stepWords", () => {
  const move = (fields) => stepWords({ kind: "move", says: "As written.", max_time_s: 5, ...fields });

  it.each([
    [{ motion: "drive", distance_m: 0.3, speed_mps: 0.1 }, "Drive 0.3 m forward at 0.1 m/s"],
    [{ motion: "drive", distance_m: -0.2 }, "Drive 0.2 m back"],
    [{ motion: "fly", distance_m: 0.5, speed_mps: 0.25 }, "Fly 0.5 m forward at 0.25 m/s"],
    [{ motion: "turn", angle_rad: Math.PI / 4, speed_radps: 0.3 }, "Turn 45.0° to the left at 17.2°/s"],
    [{ motion: "turn", angle_rad: -Math.PI / 2 }, "Turn 90.0° to the right"],
    [{ motion: "joint", part: "shoulder", angle_rad: -Math.PI / 36 }, "Turn shoulder by -5.0°"],
    [{ motion: "gripper", gap_m: 0.107 }, "Move the gripper to a gap of 0.107 m"],
    [{ motion: "gripper", gap_m: 0 }, "Move the gripper to a gap of 0 m"],
    [{ motion: "take_off", height_m: 0.5, speed_mps: 0.2 }, "Take off to 0.5 m at 0.2 m/s"],
    [{ motion: "hover", hold_s: 10 }, "Hover for 10 s"],
    [{ motion: "land" }, "Land"],
  ])("tells the move %j by its numbers", (fields, words) => {
    expect(move(fields)).toBe(words);
  });

  it("knows every motion of the shared list", () => {
    const numbers = { distance_m: 1, angle_rad: 1, height_m: 1, gap_m: 1, hold_s: 1, part: "elbow" };
    for (const { value } of values("gateway:calibration_step_kind")) expect(move({ ...numbers, motion: value }), value).not.toBe("As written.");
  });

  it("uses the sentence of the plan for other steps and when a number is missing", () => {
    expect(stepWords(baseMotion.steps[0])).toBe("Clear the lane in front of the rover.");
    expect(move({ motion: "drive" })).toBe("As written.");
    expect(move({ motion: "joint", angle_rad: 1 })).toBe("As written.");
  });

  it("names the caps, and none when the plan has none", () => {
    expect(capWords(baseMotion.steps[1])).toBe("It ends after 0.25 m or 5 s at the latest.");
    expect(capWords({ max_angle_rad: Math.PI })).toBe("It ends after 180.0° at the latest.");
    expect(capWords({})).toBe("");
  });
});

describe("tests of a run", () => {
  it("takes the result from the run, and 'now' for the test at hand", () => {
    expect(plan.tests.map((test) => testState(test, waiting))).toEqual(["passed", "passed", "now", "deferred"]);
    expect(testState(pickBox, held)).toBe("open");
    expect(testState(pickBox, { ...held, tests: undefined })).toBe("open");
  });

  it("counts a test as done only when it has a result and does not run again", () => {
    expect(progress(plan, waiting)).toEqual({ done: 3, total: 4 });
    const again = { ...waiting, tests: waiting.tests.map((t) => ({ ...t, result: "failed", says: "No." })) };
    expect(progress(plan, again)).toEqual({ done: 3, total: 4 });
  });

  it("has a chip with words for every result, and only a pass is green", () => {
    for (const { value } of values("onboarding:test_result")) {
      const chip = stateChip(value);
      expect(chip.title).toBe(means("onboarding:test_result", value));
      expect(chip.tone).toBe({ passed: "live", failed: "danger" }[value] ?? "muted");
    }
    expect(stateChip("open")).toMatchObject({ tone: "faint", text: "Not run" });
    expect(stateChip("now")).toMatchObject({ tone: "coral", text: "Now" });
  });

  it("says why a test waits: the run first, then the plan", () => {
    expect(testSays(placeOnMule, waiting)).toBe("Waits for mule-01.");
    expect(testSays(placeOnMule, held)).toBe("Needs the deck of the mule.");
    expect(testSays(streams, waiting)).toBeNull();
  });

  it("puts each step before, at or after the one that counts", () => {
    const steps = (state, run, result) => [1, 2, 3].map((n) => stepState(n, state, run, result));
    expect(steps("now", held)).toEqual(["done", "now", "open"]);
    expect(steps("passed", held)).toEqual(["done", "done", "done"]);
    expect(steps("failed", held, { result: "failed", step: 2 })).toEqual(["done", "decided", "open"]);
    expect(steps("failed", held, { result: "passed", step: 2 })).toEqual(["open", "open", "open"]);
    expect(steps("skipped", held, { result: "skipped" })).toEqual(["open", "open", "open"]);
    expect(steps("open", held)).toEqual(["open", "open", "open"]);
  });

  it("groups by tier and leaves out empty groups", () => {
    expect(tierGroups(plan).map((g) => [g.title, g.tests.length])).toEqual([["Nothing moves", 1], ["Small, slow moves", 1], ["Whole skills", 2]]);
    expect(tierGroups({ tests: [pickBox] })).toHaveLength(1);
  });

  it("gives the tries of one test, the newest first", () => {
    const results = [{ test_id: "a", try: 1 }, { test_id: "b", try: 1 }, { test_id: "a", try: 2 }];
    expect(triesOf(results, "a").map((r) => r.try)).toEqual([2, 1]);
  });
});

describe("who must be there", () => {
  const problem = (test, names) => startProblem(test, { name: "Sam", watcher: "", pilot: "", ...names });
  const flight = { ...pickBox, pilot: true };

  it("asks for nobody when nothing moves", () => expect(problem(streams)).toBeNull());

  it("needs a second person at the physical stop", () => {
    expect(problem(baseMotion)).toBe("Name the person at the physical stop.");
    expect(problem(baseMotion, { watcher: " sam " })).toBe("The person at the physical stop must be somebody else than you.");
    expect(problem(baseMotion, { watcher: "Leo" })).toBeNull();
  });

  it("needs a safety pilot for a flight, who does not run the app", () => {
    expect(problem(flight, { watcher: "Leo" })).toBe("Name the safety pilot.");
    expect(problem(flight, { watcher: "Leo", pilot: "Sam" })).toBe("The safety pilot must be somebody else than you.");
    expect(problem(flight, { watcher: "Leo", pilot: "Mia" })).toBeNull();
  });
});

describe("holdProblem", () => {
  const status = (stop, link) => ({ stop: { value: stop }, link: { value: link } });

  it("lets the button work only for a robot that may move", () => {
    expect(holdProblem({ status: status("none", "ok") })).toBeNull();
    expect(holdProblem({ status: status("none", "amber") })).toBeNull();
    expect(holdProblem({ status: null })).toBeNull();
    expect(holdProblem({ status: status("confirmed", "ok") })).toBe("Stopped. Re-arm it first.");
    expect(holdProblem({ status: status("none", "lost") })).toBe(means("gateway:link_state", "lost"));
  });

  it("does not take unknown for fine", () => {
    expect(holdProblem({ status: status("unknown", "ok") })).toMatch(/Nobody knows/);
    expect(holdProblem({ status: status("none", "unknown") })).toMatch(/unknown/);
  });

  it("is off when the Composer does not answer", () => {
    expect(holdProblem({ status: status("none", "ok"), down: true })).toMatch(/The robot holds/);
  });
});

describe("values", () => {
  it.each([
    [0.06, "m", "0.06 m"],
    [0.0004, "m", "0.0004 m"],
    [0.1 + 0.2, "m/s", "0.3 m/s"],
    [12345.6, "N", "12346 N"],
    [0, "m", "0 m"],
    [0.1, "1", "0.1"],
    [Math.PI / 2, "rad", "90.0°"],
    [Math.PI, "rad/s", "180.0°/s"],
    [true, undefined, "Yes"],
    [false, undefined, "No"],
    ["Unitree L2", undefined, "Unitree L2"],
    [[0.107, 0.147], "m", "0.107, 0.147 (m)"],
    [[[0, 1], [2, 3]], "m", "(0, 1), (2, 3) (m)"],
    [undefined, "m", "not reported"],
    [[0.1, 0, 0.2, 0, 0, Math.PI], "m, rad", "0.1, 0, 0.2 m; 0.0°, 0.0°, 180.0°"],
    [[-Math.PI / 2, Math.PI / 2], "rad", "-90.0°, 90.0°"],
    [0.0005, "rad", "0.02865°"],
    [0, "rad", "0.0°"],
    [0.0005, "rad/s", "0.02865°/s"],
  ])("writes %j %s as %s", (value, unit, text) => {
    expect(valueText(value, unit)).toBe(text);
  });

  it("turns ids into plain names", () => {
    expect(plainName("base.stop_distance")).toBe("Base stop distance");
    expect(skillNames(["navigate_to", "drive_step"])).toBe("Navigate to, Drive step");
  });
});

describe("the calibrated version", () => {
  it("lists only the limits that changed, in the order of the package", () => {
    const more = { ...calibration.limits[0], limit_id: "base.turn_rate", old: 0.75, new: 0.5, unit: "rad/s" };
    const changes = limitChanges(pkg, { ...calibration, limits: [more, ...calibration.limits] });
    expect(changes).toEqual([{ limit_id: "base.speed", old: 0.3, new: 0.2, unit: "m/s", rule: "highest_tested" }, more]);
  });

  it("finds the value before: a fact, a limit, or none", () => {
    expect(valueBefore(pkg, "arm.reach_limit")).toBe("0.411 m");
    expect(valueBefore(pkg, "base.speed")).toBe("at most 0.3 m/s");
    expect(valueBefore(pkg, "base.stop_distance")).toBeNull();
  });

  it("writes a limit with the bounds it has", () => {
    expect(limitText({ min: 0.107, max: 0.147, unit: "m" })).toBe("0.107 m to 0.147 m");
    expect(limitText({ min: 0.05, unit: "m" })).toBe("at least 0.05 m");
    expect(limitText({ unit: "m" })).toBe("not reported");
  });

  it("finds the newest version of this run and passes over one of another run", async () => {
    const files = { 2: { run_id: "c6", version: 2 }, 3: { run_id: "c7", version: 3 }, 4: { run_id: "c7", version: 4 } };
    const load = async (version) => files[version] ?? null;
    expect(await newestCalibration(load, "c7", 1)).toBe(files[4]);
    expect(await newestCalibration(load, "c7", 4)).toBeNull();
    expect(await newestCalibration(load, "c5", 1)).toBeNull();
  });

  it("covers a partner only when its waiting test ran", () => {
    const mulePlan = { ...plan, tests: [streams, { ...placeOnMule, deferred: undefined, robot_id: "mule-01" }] };
    const run = (result) => ({ ...waiting, now: undefined, tests: [{ test_id: "place_on_mule", result }] });
    expect(partnersOf(mulePlan, run("passed"))).toEqual(["mule-01"]);
    expect(partnersOf(mulePlan, run("failed"))).toEqual(["mule-01"]);
    expect(partnersOf(mulePlan, run("deferred"))).toEqual([]);
    expect(partnersOf(plan, waiting)).toEqual([]);
  });

  it("makes the fields of every verdict, and refuses one with something missing", () => {
    const { versions } = example("onboarding", "final_decision--test-again");
    const page = (fields) => checkPage({ schema: "hive.final_decision/v1", by: "Sam", ...finalDecision({ versions, ...fields }) });
    expect(page({ verdict: "approve", says: "ignored" })).not.toHaveProperty("says");
    expect(page({ verdict: "test_again", tests: ["pick_box"], says: " Crooked. " })).toMatchObject({ tests: ["pick_box"], says: "Crooked." });
    expect(page({ verdict: "reject", says: "Wrong robot." }).says).toBe("Wrong robot.");
    expect(() => finalDecision({ versions, verdict: "test_again", says: "Crooked." })).toThrow("Choose the tests");
    expect(() => finalDecision({ versions, verdict: "reject", says: "  " })).toThrow("Give a reason.");
  });
});
