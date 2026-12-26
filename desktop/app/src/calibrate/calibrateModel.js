// Works out what the calibration screens say: steps in words, the state of each test, values, and what calibration changed.
import { label, means } from "../api/words.js";
import { degrees } from "../ui/text.js";

const NONE = "not reported";
const finite = (x) => typeof x === "number" && Number.isFinite(x);
const REACHED = new Set(["passed", "failed", "skipped", "deferred", "stopped"]);

/* A small fit error must not be rounded to zero, so this counts digits and not decimals. */
function digits(value) {
  const short = Math.abs(value) >= 1000 ? Math.round(value) : Number(value.toPrecision(4));
  return String(short + 0);
}

/* One decimal like everywhere, but a small angle or fit error must not read as zero. */
function angle(rad) {
  const inDegrees = (rad * 180) / Math.PI;
  return inDegrees !== 0 && Math.abs(inDegrees) < 0.05 ? `${digits(inDegrees)}°` : degrees(rad);
}

const PLAIN_UNITS = new Set([undefined, "", "1"]);

/** One value of a package, a limit or a measurement as text. Angles are shown in degrees. */
export function valueText(value, unit) {
  if (value === undefined || value === null) return NONE;
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value)) {
    // A mount pose: x, y and z in metres, then roll, pitch and yaw.
    if (unit === "m, rad" && value.length === 6) {
      return `${valueText(value.slice(0, 3))} m; ${valueText(value.slice(3), "rad")}`;
    }
    if (unit?.startsWith("rad")) return value.map((part) => valueText(part, unit)).join(", ");
    const inner = value.map((part) => (Array.isArray(part) ? `(${valueText(part)})` : valueText(part))).join(", ");
    return PLAIN_UNITS.has(unit) ? inner : `${inner} (${unit})`;
  }
  if (!finite(value)) return String(value);
  if (unit === "rad") return angle(value);
  if (unit?.startsWith("rad/")) return `${angle(value)}${unit.slice(3)}`;
  return PLAIN_UNITS.has(unit) ? digits(value) : `${digits(value)} ${unit}`;
}

/** "base_motion" -> "Base motion", "base.stop_distance" -> "Base stop distance" */
export function plainName(id) {
  const text = String(id).replace(/[._]+/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export const skillNames = (skills) => skills.map((skill) => label("package:skill", skill)).join(", ");

const at = (speed, unit) => (finite(speed) ? ` at ${valueText(speed, unit)}` : "");

function moveWords(step) {
  const { motion, distance_m, angle_rad, height_m, gap_m, hold_s, speed_mps, speed_radps } = step;
  const way = `${valueText(Math.abs(distance_m), "m")} ${distance_m < 0 ? "back" : "forward"}${at(speed_mps, "m/s")}`;
  if (motion === "drive" && finite(distance_m)) return `Drive ${way}`;
  if (motion === "fly" && finite(distance_m)) return `Fly ${way}`;
  if (motion === "turn" && finite(angle_rad)) {
    return `Turn ${degrees(Math.abs(angle_rad))} to the ${angle_rad < 0 ? "right" : "left"}${at(speed_radps, "rad/s")}`;
  }
  if (motion === "joint" && finite(angle_rad) && step.part) return `Turn ${step.part} by ${degrees(angle_rad)}${at(speed_radps, "rad/s")}`;
  if (motion === "gripper" && finite(gap_m)) return `Move the gripper to a gap of ${valueText(gap_m, "m")}`;
  if (motion === "take_off" && finite(height_m)) return `Take off to ${valueText(height_m, "m")}${at(speed_mps, "m/s")}`;
  if (motion === "hover" && finite(hold_s)) return `Hover for ${valueText(hold_s, "s")}`;
  if (motion === "land") return "Land";
  return null;
}

/** A move is told by its numbers, so that nobody stands beside a robot with other numbers in mind. */
export function stepWords(step) {
  return (step.kind === "move" && moveWords(step)) || step.says;
}

/** Where the step ends in any case, or "" when the plan names no cap. */
export function capWords(step) {
  const caps = [
    finite(step.max_distance_m) && valueText(step.max_distance_m, "m"),
    finite(step.max_angle_rad) && degrees(step.max_angle_rad),
    finite(step.max_time_s) && valueText(step.max_time_s, "s"),
  ].filter(Boolean);
  return caps.length ? `It ends after ${caps.join(" or ")} at the latest.` : "";
}

const entryOf = (test, run) => run.tests?.find((entry) => entry.test_id === test.test_id);

export function testState(test, run) {
  if (run.now?.test_id === test.test_id) return "now";
  return entryOf(test, run)?.result ?? "open";
}

const TONES = { now: "coral", passed: "live", failed: "danger", open: "faint" };

export function stateChip(state) {
  const tone = TONES[state] ?? "muted";
  if (state === "now") return { tone, text: "Now", title: "This test runs or waits at this moment." };
  if (state === "open") return { tone, text: "Not run", title: "This test has not run yet." };
  return { tone, text: label("onboarding:test_result", state), title: means("onboarding:test_result", state) };
}

/** Why a test failed, was skipped or waits. */
export const testSays = (test, run) => entryOf(test, run)?.says ?? test.deferred?.says ?? null;

export function progress(plan, run) {
  const done = plan.tests.filter((test) => REACHED.has(testState(test, run))).length;
  return { done, total: plan.tests.length };
}

/** "done" | "now" | "decided" | "open" for step number n, counted from 1. */
export function stepState(n, state, run, result) {
  const compare = (decider, there) => (n < decider ? "done" : n === decider ? there : "open");
  if (state === "now") return compare(run.now.step, "now");
  if (state === "passed") return "done";
  if (result?.step && result.result === state) return compare(result.step, "decided");
  return "open";
}

const TIERS = [
  [1, "Nothing moves"],
  [2, "Small, slow moves"],
  [3, "Whole skills"],
];

export const tierGroups = (plan) =>
  TIERS.map(([tier, title]) => ({ tier, title, tests: plan.tests.filter((test) => test.tier === tier) })).filter((group) => group.tests.length > 0);

/** The tries of one test, the newest first. */
export const triesOf = (results, testId) => results.filter((r) => r.test_id === testId).sort((a, b) => b.try - a.try);

const same = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();

/** What is still missing before a test may start, as one sentence, or null. */
export function startProblem(test, { name, watcher, pilot }) {
  if (test.tier > 1) {
    if (!watcher.trim()) return "Name the person at the physical stop.";
    if (name && same(watcher, name)) return "The person at the physical stop must be somebody else than you.";
  }
  if (test.pilot) {
    if (!pilot.trim()) return "Name the safety pilot.";
    if (name && same(pilot, name)) return "The safety pilot must be somebody else than you.";
  }
  return null;
}

const limitOf = (pkg, id) => pkg.limits.find((limit) => limit.id === id);

/** The limits that calibration made stricter, in the order of the package. */
export function limitChanges(pkg, calibration) {
  const place = new Map(pkg.limits.map((limit, i) => [limit.id, i]));
  const order = (change) => place.get(change.limit_id) ?? place.size;
  return calibration.limits
    .map(({ limit_id, old, new: next, unit, rule }) => ({ limit_id, old, new: next, unit, rule }))
    .sort((a, b) => order(a) - order(b));
}

export function limitText(limit) {
  const { min, max, unit } = limit;
  if (min !== undefined && max !== undefined) return `${valueText(min, unit)} to ${valueText(max, unit)}`;
  if (max !== undefined) return `at most ${valueText(max, unit)}`;
  return min !== undefined ? `at least ${valueText(min, unit)}` : NONE;
}

/** The value of a fact or a limit in the reviewed version, or null when it had none. */
export function valueBefore(pkg, id) {
  const fact = pkg.facts.find((f) => f.id === id);
  if (fact) return valueText(fact.value, fact.unit);
  const limit = limitOf(pkg, id);
  return limit ? limitText(limit) : null;
}

/** Why the held button of a step is off, or null. The gateway checks again by itself. */
export function holdProblem({ status, down }) {
  if (down) return "The robot holds. The gateway stops a held button by itself.";
  const stop = status?.stop?.value;
  if (stop === "unknown") return "Nobody knows whether the robot is stopped. Look at the Fleet tab.";
  if (stop !== undefined && stop !== "none") return "Stopped. Re-arm it first.";
  const link = status?.link?.value;
  if (link === "unknown") return "The link to the robot is unknown.";
  return link === undefined || link === "ok" || link === "amber" ? null : means("gateway:link_state", link);
}

/* Only a guard against a service that answers every number. */
const MOST_VERSIONS = 50;

/** The newest calibration.json that this run wrote for a robot, or null. Each round of tests writes one more version,
    and no page names the newest number, so the search ends at the first version that is not there.
    load(version) gives the calibration, any other file of a version without one, or null when there is no such version. */
export async function newestCalibration(load, runId, afterVersion) {
  let newest = null;
  for (let version = afterVersion + 1; version <= afterVersion + MOST_VERSIONS; version += 1) {
    const found = await load(version);
    if (!found) return newest;
    if (found.run_id === runId) newest = found;
  }
  return newest;
}

const RAN = new Set(["passed", "failed"]);

/** Other robots whose waiting test ran in this run. The final decision covers them too. */
export function partnersOf(plan, run) {
  const ran = plan.tests.filter((test) => test.robot_id !== run.robot_id && RAN.has(testState(test, run)));
  return [...new Set(ran.map((test) => test.robot_id))];
}

/** The fields of the final decision for sendFinal, or an Error with what is missing. */
export function finalDecision({ versions, verdict, tests = [], says = "" }) {
  const reason = says.trim();
  if (verdict === "approve") return { versions, verdict };
  if (verdict === "test_again" && tests.length === 0) throw new Error("Choose the tests that run again.");
  if (!reason) throw new Error("Give a reason.");
  return verdict === "test_again" ? { versions, verdict, tests, says: reason } : { versions, verdict, says: reason };
}
