// Decides which hand-drive buttons work now and why not, which key means which button, and how the buttons are grouped.
import { means, word } from "../api/words.js";
import { degrees, number } from "../ui/text.js";

const no = (reason) => ({ enabled: false, reason });

export function controlState({ control, pkg, status, name }) {
  if (!pkg || !status || !control || pkg.robot_id !== status.robot_id) return no("The robot's button list is not loaded.");

  const gap = (pkg.gaps ?? []).find((g) => g.blocks === "all_motion");
  if (gap) return no(`A setting of the robot is unsafe: ${gap.text}`);

  const mode = status.mode?.value;
  const by = status.mode_by?.value;
  if (mode === "pilot") return no("Safety pilot has control");
  if (mode === "test") return no("A calibration run has control");
  if (mode === "manual" && by && by !== name) return no(`${by} drives this robot`);
  if (!word("gateway:control_mode", mode).known) return no("The app does not know who controls the robot.");

  const stop = status.stop?.value;
  if (!word("gateway:stop_state", stop).known) return no("The app does not know whether the robot is stopped.");
  if (stop !== "none") return no("Stopped. Re-arm it first.");

  const link = status.link?.value;
  if (link !== "ok" && link !== "amber") return no(means("gateway:link_state", link));

  if (!control.passed) return no("Its slow test has not passed yet.");
  return { enabled: true, reason: null };
}

const FORWARD = ["drive_forward", "fly_forward"];
const BACK = ["drive_back", "fly_back"];
const LEFT = ["turn_left", "fly_left"];
const RIGHT = ["turn_right", "fly_right"];

export const KEYS = {
  w: FORWARD,
  ArrowUp: FORWARD,
  s: BACK,
  ArrowDown: BACK,
  a: LEFT,
  ArrowLeft: LEFT,
  d: RIGHT,
  ArrowRight: RIGHT,
};

/* Shift or Caps Lock must not change the key between press and release. */
export const plainKey = (key) => (key?.length === 1 ? key.toLowerCase() : key);

export function controlForKey(controls, key) {
  const plain = plainKey(key);
  const wanted = Object.hasOwn(KEYS, plain) ? KEYS[plain] : [];
  return wanted.find((id) => controls?.some((c) => c.id === id)) ?? null;
}

const HEIGHT = new Set(["fly_up", "fly_down"]);

function groupOf(id) {
  if (HEIGHT.has(id) || /^(take_off|land)/.test(id)) return "height";
  if (/^(drive|turn|fly)_/.test(id)) return "drive";
  if (/^joint_/.test(id)) return "arm";
  if (/^gripper_/.test(id)) return "gripper";
  return "other";
}

export function groupControls(controls) {
  const groups = { drive: [], height: [], arm: [], gripper: [], other: [] };
  for (const control of controls ?? []) groups[groupOf(control.id)].push(control);
  return groups;
}

function valueText({ value, unit }) {
  if (unit === "rad") return degrees(value);
  if (unit === "rad/s") return `${degrees(value)}/s`;
  return number(value, unit === "1" ? "" : unit, 3);
}

export const fixedValues = (control) => (control?.values ?? []).map(valueText).join(", ");

const ON_RELEASE = {
  zero_speed: "speed goes to zero",
  hold_place: "holds its place",
  nothing: "goes on to the end of this step",
};

export const releaseText = (control) => `On release: ${ON_RELEASE[control.on_release] ?? control.on_release}`;
