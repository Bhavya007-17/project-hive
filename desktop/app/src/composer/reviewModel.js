// Works out what the review screens show and what a decision sends: texts for values, margins, open questions.
import { values } from "../api/words.js";
import { clock, degrees, number } from "../ui/text.js";

export const PANES = [
  { id: "questions", title: "Questions" },
  { id: "warnings", title: "Warnings" },
  { id: "facts", title: "Facts" },
  { id: "limits", title: "Limits" },
  { id: "skills", title: "Skills" },
  { id: "gaps", title: "Gaps" },
  { id: "streams", title: "Streams" },
  { id: "remote", title: "Remote control" },
  { id: "plan", title: "Test plan" },
];

const OVER = new Set(["done", "failed", "closed"]);
export const isOver = (run) => OVER.has(run.state);

const FACT_TONE = { confirmed: "live", unconfirmed: "warn", conflict: "danger", set_by_rule: "muted" };
export const factTone = (status) => FACT_TONE[status] ?? "warn";

/* An approval names its hash. Twelve characters are enough to compare two by eye. */
export const shortHash = (hash) => (hash ? hash.replace(/^sha256:/, "").slice(0, 12) : "not reported");

/** Day and time, because approvals and measurements can be weeks old. */
export function dateTime(at) {
  if (!Number.isFinite(at)) return "not reported";
  const day = new Date(at * 1000);
  const two = (n) => String(n).padStart(2, "0");
  return `${day.getFullYear()}-${two(day.getMonth() + 1)}-${two(day.getDate())} ${clock(at)}`;
}

// ---- values with their unit

const UNIT_TEXT = { "m/s^2": "m/s²", "N*m": "N m", 1: "" };
const DIGITS = 4; // a reviewer compares these numbers with the code

/** A number as it is read: angles in degrees, the rest in the unit of the page. */
export function quantityText(value, unit = "") {
  if (unit === "rad") return degrees(value);
  if (unit === "rad/s" || unit === "rad/s^2") {
    return Number.isFinite(value) ? `${degrees(value)}/${unit === "rad/s" ? "s" : "s²"}` : degrees(value);
  }
  return number(value, UNIT_TEXT[unit] ?? unit, DIGITS);
}

export function limitText({ min, max, unit }) {
  if (min !== undefined && max !== undefined) return `${quantityText(min, unit)} to ${quantityText(max, unit)}`;
  if (max !== undefined) return `at most ${quantityText(max, unit)}`;
  if (min !== undefined) return `at least ${quantityText(min, unit)}`;
  return "not reported";
}

const hiddenNames = values("package:hidden_field_name").map((entry) => entry.value);

/** True when one part of the name is, or ends with, a name of the list. "-" and "_" count as the same. */
export function isHiddenName(name) {
  const parts = String(name).toLowerCase().replaceAll("-", "_").split(".");
  return parts.some((part) => hiddenNames.some((hidden) => part.endsWith(hidden)));
}

function listText(value, unit) {
  if (value.every((entry) => typeof entry === "number")) {
    // A mount pose: x, y, z in metres, then roll, pitch, yaw.
    if (unit === "m, rad" && value.length === 6) {
      return `${value.slice(0, 3).map((n) => quantityText(n)).join(", ")} m; ${value.slice(3).map(degrees).join(", ")}`;
    }
    if (unit?.startsWith("rad")) return value.map((n) => quantityText(n, unit)).join(", ");
  }
  const text = value.map((entry) => (Array.isArray(entry) ? `(${entry.map(plainText).join(", ")})` : plainText(entry))).join(", ");
  return unit ? `${text} ${UNIT_TEXT[unit] ?? unit}` : text;
}

const plainText = (value) => (typeof value === "number" ? quantityText(value) : String(value));

export function factText({ id, value, unit }) {
  if (isHiddenName(id)) return "present";
  if (Array.isArray(value)) return value.length ? listText(value, unit) : "none";
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (typeof value === "number") return quantityText(value, unit);
  if (value === undefined || value === null) return "not reported";
  return unit ? `${value} ${unit}` : String(value);
}

/** The caps of one step of a test, from its numbers. */
export function stepCaps(step) {
  const caps = [
    step.speed_mps !== undefined && quantityText(step.speed_mps, "m/s"),
    step.speed_radps !== undefined && quantityText(step.speed_radps, "rad/s"),
    step.max_distance_m !== undefined && `at most ${quantityText(step.max_distance_m, "m")}`,
    step.max_angle_rad !== undefined && `at most ${quantityText(step.max_angle_rad, "rad")}`,
    step.max_time_s !== undefined && `at most ${quantityText(step.max_time_s, "s")}`,
  ];
  return caps.filter(Boolean).join(", ");
}

// ---- margins

const perDegree = Math.PI / 180;
export const inDegrees = (unit) => unit.startsWith("rad");
const TYPED = { rad: "degrees", "rad/s": "degrees per second", "rad/s^2": "degrees per second squared" };
export const typedUnit = (unit) => TYPED[unit] ?? UNIT_TEXT[unit] ?? unit;

/** A person types an angle in degrees, as the app shows it. The page wants radians. */
export function typedValue(text, unit) {
  const typed = String(text).trim();
  if (typed === "") return Number.NaN;
  const value = Number(typed);
  return inDegrees(unit) ? value * perDegree : value;
}

/* A margin has one value and does not say which end it means. So a limit with two ends takes none. */
export const takesMargin = ({ min, max }) => (min === undefined) !== (max === undefined);

/** Why this margin cannot be sent, or null. */
export function marginProblem(limit, { value, says }) {
  if (!takesMargin(limit)) return "This limit has two ends, and a margin cannot say which one it means.";
  if (!Number.isFinite(value)) return "Type a number.";
  if (limit.max !== undefined && value >= limit.max) return `The value must be lower than ${quantityText(limit.max, limit.unit)}.`;
  if (limit.max !== undefined && value < 0 && limit.quantity !== "joint_position") return "The value cannot be below zero.";
  if (limit.min !== undefined && value <= limit.min) return `The value must be higher than ${quantityText(limit.min, limit.unit)}.`;
  if (!says?.trim()) return "Say why.";
  return null;
}

// ---- answers and the decision

/** answers: { [item_id]: { answer, choice? } } */
export const openItems = (bundle, answers = {}) => bundle.questions.filter((item) => !answers[item.item_id]);

/** What a person may answer on one question: the list value, and the choice for "choose". */
export function answersFor(item) {
  return values("onboarding:item_answer")
    .map((entry) => entry.value)
    .filter((answer) => {
      if (answer === "choose") return Boolean(item.choices?.length);
      if (answer === "opt_in") return item.kind === "glue";
      return true;
    });
}

/** The pane that shows what a question is about, or null when no pane has it. */
export function paneOf(item, pkg) {
  if (item.kind === "body_prompt") return pkg?.body_prompt ? "skills" : null;
  if (!item.about || !pkg) return null;
  const has = (list) => list.some((entry) => entry.id === item.about);
  if (has(pkg.facts)) return "facts";
  if (has(pkg.limits)) return "limits";
  if (has(pkg.gaps)) return "gaps";
  return null;
}

function answerLine(bundle, itemId, { answer, choice }) {
  const item = bundle.questions.find((question) => question.item_id === itemId);
  if (!item) throw new Error(`The question ${itemId} is not in this version. Load it again.`);
  if (!answersFor(item).includes(answer)) throw new Error(`"${answer}" does not answer this question: ${item.asks}`);
  if (answer !== "choose") return { item_id: itemId, answer };
  if (!item.choices.some((entry) => entry.choice === choice)) throw new Error(`Pick one of the values: ${item.asks}`);
  return { item_id: itemId, answer, choice };
}

/** The fields for sendReview(). Throws an Error with words for the person when something is missing. */
export function reviewDecision({ bundle, answers = {}, margins = [], says, verdict }) {
  const lines = Object.entries(answers).map(([itemId, answer]) => answerLine(bundle, itemId, answer));
  const unsent = lines.length + margins.length > 0;
  if (verdict === "change") {
    if (!unsent) throw new Error("Answer a question or state a margin first.");
    return {
      bundle,
      verdict,
      ...(lines.length > 0 && { answers: lines }),
      ...(margins.length > 0 && { margins: margins.map(({ limit_id, value, unit, says: why }) => ({ limit_id, value, unit, says: why.trim() })) }),
    };
  }
  if (verdict === "approve") {
    if (bundle.questions.length > 0) throw new Error("Answer the open questions first.");
    if (unsent) throw new Error("Send your answers first.");
    return { bundle, verdict };
  }
  if (verdict === "reject") {
    if (!says?.trim()) throw new Error("Say why you reject it.");
    return { bundle, verdict, says: says.trim() };
  }
  throw new Error(`"${verdict}" is not a decision of the review.`);
}
