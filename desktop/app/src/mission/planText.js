// Turns the parts of a plan into plain sentences: checks, rights, planned extra looks and places.
import { label, margin, word } from "../api/words.js";
import { degrees, number, partWords, taskName } from "../ui/text.js";

/* One pair for each entry of executive:check: what must be true, and the same with "negate". */
const PATTERNS = {
  mapped: ["the map covers at least {1} of {0}", "the map covers less than {1} of {0}"],
  pose_known: ["the place of {0} is known within {1} and {2}", "the place of {0} is not known within {1} and {2}"],
  at: ["{0} stands at {1}, within {2}", "{0} does not stand at {1}, within {2}"],
  docked: ["{0} is beside {1}, with a gap of {2}", "{0} is not beside {1} with a gap of {2}"],
  facing: ["from where {0} stands, {1} would see {2} well enough", "from where {0} stands, {1} would not see {2} well enough"],
  still: ["{0} stands still", "{0} moves"],
  airborne: ["{0} is in the air", "{0} is not in the air"],
  landed: ["{0} is on the ground inside {1}", "{0} is not on the ground inside {1}"],
  located: ["the map knows where {0} is, within {1}", "the map does not know where {0} is, within {1}"],
  color: ["{0} is {1}", "{0} is not {1}"],
  class: ["{0} is a {1}", "{0} is not a {1}"],
  bound: ["{0} is tied to one box the rover sees", "{0} is not tied to one box the rover sees"],
  refound: ["{1} sees {0} where the map says it is", "{1} does not see {0} where the map says it is"],
  held_by: ["{0} is held by {1}", "{0} is not held by {1}"],
  on: ["{0} is on {1}", "{0} is not on {1}"],
  in_zone: ["{0} is inside {1}", "{0} is not inside {1}"],
  empty: ["nothing is at {0}", "something is at {0}"],
  clear: ["{0} is clear", "{0} is not clear"],
  arena_ok: ["the floor meets the layout rules", "the floor does not meet the layout rules"],
  saved: ["every file of {0} is saved", "not every file of {0} is saved"],
};

const BOUND_TO = ["{0} is tied to {1}", "{0} is not tied to {1}"];
const APART_FROM = ["{0} is clear apart from {rest}", "{0} is not clear apart from {rest}"];

const plain = (id) => id.replaceAll("_", " ").replace(".", ", ");

function inUnit(value, unit) {
  if (unit === "rad") return degrees(value);
  if (unit === "share 0 to 1") return number(value * 100, "%", 0);
  return number(value, unit, 3);
}

/* The page carries only the id of a bound. Its start value comes from the list. */
function marginWords(id) {
  let entry;
  try {
    entry = margin(id);
  } catch {
    return id;
  }
  if (!Array.isArray(entry.start)) return inUnit(entry.start, entry.unit);
  const [low, high] = entry.start;
  return `${number(low, "", 3)} to ${inUnit(high, entry.unit)}`;
}

/* The goal has no id for its object yet. Only a color check of the goal says what it looks like. */
function targetWords(goalChecks) {
  const about = (pred) => goalChecks.find((check) => check.pred === pred && check.args[0] === "target" && !check.negate)?.args[1];
  const color = about("color");
  return color ? `the ${color} ${about("class") ?? "box"}` : "the target";
}

function argWords(arg, kind, goalChecks) {
  if (arg === undefined) return "not reported";
  if (arg === "target") return targetWords(goalChecks);
  if (arg.startsWith("M-")) return marginWords(arg);
  if (arg === "{pose}") return "the chosen place";
  if (/^\{.+\}$/.test(arg)) return `the chosen ${plain(arg.slice(1, -1))}`;
  if (arg.endsWith(".last_spot")) return `the last place of ${argWords(arg.slice(0, -".last_spot".length), "object", goalChecks)}`;
  if (arg.includes("/")) return partWords(arg);
  /* An id without a digit is the name of a place, also where the list says "region" or "entity". */
  const isName = ["zone", "pose_ref", "sensor", "color_word", "class_word"].includes(kind) || !/\d/.test(arg);
  return isName ? plain(arg) : arg;
}

/** A robot or object id at the start keeps its spelling: only a sentence that starts with a word gets a capital. */
const sentence = (text) => (/^[a-z]+( |,)/.test(text) ? text.charAt(0).toUpperCase() + text.slice(1) : text);

/** goalChecks: the goal_checks of the plan. They tell what "the target" looks like. */
export function checkWords(check, goalChecks = []) {
  const { pred, args = [], negate } = check;
  const kinds = word("executive:check", pred).args ?? [];
  /* "The red box is red" says nothing, so these two checks do not use the look of the target. */
  const plainTarget = pred === "color" || pred === "class";
  const shown = args.map((arg, i) => (plainTarget && arg === "target" ? "the target" : argWords(arg, kinds[i], goalChecks)));
  let pattern = PATTERNS[pred];
  if (!pattern) return `${negate ? "Not: " : ""}${label("executive:check", pred)}${shown.length ? `: ${shown.join(", ")}` : ""}`;
  if (pred === "bound" && args.length > 1) pattern = BOUND_TO;
  if (pred === "clear" && args.length > 1) pattern = APART_FROM;
  const text = pattern[negate ? 1 : 0]
    .replaceAll("{rest}", () => shown.slice(1).join(", "))
    .replace(/\{(\d)\}/g, (_, i) => shown[i] ?? "not reported");
  return sentence(text);
}

const RIGHTS = { motion: "the right to move", mule_deck: "the deck" };

export function needsWords(task) {
  const names = (task.needs ?? []).map((need) => RIGHTS[need] ?? label("executive:shared_resource", need).toLowerCase());
  return names.length ? `Needs ${names.join(" and ")}.` : "";
}

export function skippedWords(task) {
  return task.only_if_unproven ? `Only if ${taskName(task.only_if_unproven)} is not proved.` : "";
}

/** Where a move goes. A pose in curly brackets has no place yet: code picks it when the task starts. */
export function placeWords(task) {
  const pose = task.success?.find((check) => check.pred === "at")?.args[1];
  if (!pose) return "";
  return /^\{.+\}$/.test(pose) ? "Place chosen when the task starts." : `Goes to ${plain(pose)}.`;
}
