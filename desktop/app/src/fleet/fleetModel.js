// Decides what the Fleet tab says about a robot: who controls it, whether it may be re-armed, how old the values are, and what was refused.
import { useSyncExternalStore } from "react";
import { serverNow } from "../api/time.js";
import { label, means, word } from "../api/words.js";
import { waitingItems } from "../shell/waitingItems.js";

/** The fleet service sends once a second, so three missing messages make the values old. */
export const STALE_S = 3;

const STOP = "gateway:stop_state";
const MODE = "gateway:control_mode";
const CAUSE = "gateway:latch_cause";
const NO_STOP_KNOWN = "The app does not know whether the robot is stopped.";

/* "unknown" is a value of every field of the fleet status, not a word of the lists. */
function causeText(field) {
  if (!field) return "cause not reported";
  return field.value === "unknown" ? "cause unknown" : label(CAUSE, field.value);
}

/** title says what the word means. The first case that fits wins: an alarm hides everything else. */
export function modeText(status) {
  const stop = status?.stop?.value;
  const mode = status?.mode?.value;
  const cause = causeText(status?.stop_cause);

  if (stop === "not_held") return { text: "Not held", tone: "danger", title: means(STOP, stop) };
  if (stop === "stopping") return { text: "Stopping", tone: "warn", title: means(STOP, stop) };
  if (stop === "confirmed") return { text: `Stopped: ${cause}`, tone: "danger", title: means(STOP, stop) };
  if (stop === "holding") return { text: `Holding on the spot: ${cause}`, tone: "warn", title: means(STOP, stop) };
  if (mode === "pilot") return { text: "Safety pilot has control", tone: "warn", title: means(MODE, mode) };
  // Not knowing about a stop must never look like a robot that works.
  if (stop !== "none") return { text: "Unknown", tone: "warn", title: NO_STOP_KNOWN };
  if (mode === "manual") {
    const by = status.mode_by?.value;
    const who = !by || by === "unknown" ? "name not reported" : by;
    return { text: `Driven by hand: ${who}`, tone: "coral", title: means(MODE, mode) };
  }
  if (mode === "test") return { text: "Calibration run", tone: "coral", title: means(MODE, mode) };
  if (mode === "agent") return { text: "Agent", tone: "live", title: means(MODE, mode) };
  return { text: "Unknown", tone: "warn", title: "The app does not know who controls the robot." };
}

/** The gateway decides again when the button is pressed. These reasons only save a press that cannot work. */
export function rearmState(status, name) {
  const stop = status?.stop?.value;
  if (stop === undefined || stop === "none") return { shown: false, enabled: false, reasons: [] };
  const reasons = (status.rearm_blocked ?? [])
    // The person answers this one in the dialog, with the tick that they looked at the robot.
    .filter((code) => code !== "physical_stop_unknown")
    .map((code) => means("gateway:refusal", code));
  if (!word(STOP, stop).known) reasons.push(NO_STOP_KNOWN);
  if (!Number.isInteger(status.latch_epoch?.value)) reasons.push("The number of the stop is not known.");
  if (!name) reasons.push("Type your name first.");
  return { shown: true, enabled: reasons.length === 0, reasons };
}

export const isStale = (fleet, conn, now) => conn?.up === false || !fleet || now - fleet.sent_at > STALE_S;

/** Only a proved stop counts as stopped: a robot that is stopping or not held still moves. */
export function fleetLine(robots) {
  const count = (test) => robots.filter((r) => test(r.stop.value)).length;
  const parts = [
    `${robots.length} ${robots.length === 1 ? "robot" : "robots"}`,
    `${count((stop) => stop === "confirmed" || stop === "holding")} stopped`,
  ];
  const others = [
    [count((stop) => stop === "stopping"), "stopping"],
    [count((stop) => stop === "not_held"), "not held"],
    [count((stop) => !word(STOP, stop).known), "unknown"],
  ];
  for (const [n, says] of others) if (n) parts.push(`${n} ${says}`);
  return parts.join(", ");
}

/** The words of the questions that wait for a person, by robot. The bell in the header uses the same rule. */
export function questionsByRobot(mission) {
  const asked = new Set(waitingItems({ mission }).map((item) => item.id));
  const waiting = (mission?.hand_ups ?? []).filter((entry) => asked.has(entry.attempt_id));
  return Object.fromEntries(waiting.map((entry) => [entry.robot_id, entry.hand_up.words]));
}

const isPlain = (value) => value === null || typeof value !== "object";

/** One row for each plain value of a message: [["pose.x", "1.2"], ...]. A list of plain values stays in one row. */
export function valueRows(message, path = "") {
  if (isPlain(message)) return [[path || "value", String(message)]];
  const entries = Object.entries(message);
  if (entries.length === 0 || (Array.isArray(message) && message.every(isPlain))) return [[path || "value", JSON.stringify(message)]];
  return entries.flatMap(([key, value]) => valueRows(value, path ? `${path}.${key}` : key));
}

// ---- what the gateways refused in this window

const KEEP = 50;
const NONE = [];
const listeners = new Set();
let refusals = {};
let count = 0;

function set(next) {
  refusals = next;
  for (const fn of [...listeners]) fn();
}

/** error: the RequestError of a refused request. Its page can name several checks that failed. */
export function noteRefusal(robotId, error) {
  count += 1;
  const failed = error.body?.refused?.length ? error.body.refused : [{ code: error.code, text: error.words }];
  const entry = { id: count, at: serverNow(), refused: failed };
  set({ ...refusals, [robotId]: [entry, ...(refusals[robotId] ?? [])].slice(0, KEEP) });
}

/** For tests. */
export const clearRefusals = () => set({});

function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

/** Newest first: [{ id, at, refused: [{ code, text }] }]. */
export const useRefusals = (robotId) => useSyncExternalStore(subscribe, () => refusals[robotId] ?? NONE, () => NONE);
