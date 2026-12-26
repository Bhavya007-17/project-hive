// Reads the shared files: the mission and its cases as one list of lines, the packages, and single things out of the messages.
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { schemas } from "./pages.mjs";

export const CONTRACTS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../contracts");
// contracts/mission counts its seconds from this moment; the times inside the messages already include it.
export const EPOCH = 1798113600;
const HTTP = /^(GET|POST|PUT|DELETE) (\/\S*)$/;

export const readJson = (file) => JSON.parse(fs.readFileSync(path.join(CONTRACTS, file), "utf8"));

export function readMission() {
  const text = fs.readFileSync(path.join(CONTRACTS, "mission/mission.jsonl"), "utf8");
  return text.split("\n").filter((line) => line.trim()).map((line) => JSON.parse(line));
}

export const listCases = () => readJson("mission/cases.json").map(({ id, title, ends }) => ({ id, title, ends }));

// "POST /api/exec/missions" -> { method, path }, null for a file, a topic or a service.
export function httpOf(carrier) {
  const found = HTTP.exec(carrier ?? "");
  return found && { method: found[1], path: found[2] };
}

function isPerson(line) {
  const http = httpOf(line.carrier);
  return line.from.startsWith("app.") && http !== null && http.method !== "GET";
}

export function loadScript({ caseId = null } = {}) {
  let lines = readMission();
  let picked = null;
  if (caseId) {
    picked = readJson("mission/cases.json").find((c) => c.id === caseId);
    if (!picked) throw new Error(`There is no case "${caseId}". The cases are: ${listCases().map((c) => c.id).join(", ")}.`);
    // Only the good mission has line numbers in the file, so the lines of a case count on from where it branches off.
    const own = picked.lines.map((line, i) => ({ ...line, n: picked.after + i + 1 }));
    lines = [...lines.filter((line) => line.n <= picked.after), ...own];
  }
  return {
    epoch: EPOCH,
    title: picked?.title ?? "The good mission",
    ends: picked?.ends ?? "The box stands in home base, and the mission has ended.",
    lines: lines.map((line) => ({ ...line, person: isPerson(line) })),
  };
}

// The answer to a person line: the next line that goes to the app on the same carrier.
export function answerTo(lines, index) {
  for (let i = index + 1; i < lines.length; i += 1) {
    if (lines[i].to.startsWith("app.") && lines[i].carrier === lines[index].carrier) return i;
  }
  return -1;
}

// ---- Things that are read out of the messages

export const FINAL = new Set(["done", "failed", "skipped"]);

export const taskOf = (attemptId) => attemptId?.split(".")[2];

const SAID = {
  submitted: "has taken the task", rejected: "refused the task", working: "is working", input_required: "asks for help",
  completed: "says that it is finished", failed: "says that it failed", canceled: "has stopped the task",
};
/** One sentence for a hive.status/v1 of a robot. */
export const statusWords = ({ robot_id, state, reason }) => `${robot_id} ${SAID[state]}${reason ? ` (${reason})` : ""}.`;

/** The end checklist when a person ends the mission: a robot cannot clear the floor. */
export function endPoints() {
  const points = readJson("executive/lists.json").end_point.values.map((v) => ({ point: v.value, result: "done" }));
  return points.map((p) => (p.point === "arena_handed_back" ? { ...p, result: "needs_person", words: "Clear the floor." } : p));
}

/** The task list of a plan. Finished work of the plan before it stays in the list. A task that the new plan has again starts over. */
export function newTasks(plan, before = []) {
  const inPlan = new Set(plan.tasks.map((task) => task.task_id));
  const finished = before.filter((task) => FINAL.has(task.state) && !inPlan.has(task.task_id));
  return [...finished, ...plan.tasks.map(({ task_id }) => ({ task_id, state: "waiting" }))];
}

/** The waiting tasks that are only there in case this one stays unproven, and the spares of those. */
export function spareTasks(plan, taskId, tasks = []) {
  const waiting = (id) => tasks.find((task) => task.task_id === id)?.state === "waiting";
  const spares = (plan?.tasks ?? []).filter((task) => task.only_if_unproven === taskId && waiting(task.task_id));
  return spares.flatMap((task) => [task.task_id, ...spareTasks(plan, task.task_id, tasks)]);
}

const BRINGS_BACK = new Set(["place_robot", "swap_battery"]);

/**
 * The robots that must be ready before Resume, by the rule of the Executive (covered() in resume.py): in the order of the plan, the first
 * unfinished task about a robot decides. Its own task: it must be ready. A person step that places it or changes its battery: not yet.
 */
export function robotsBeforeResume(plan, tasks = []) {
  const mustBeReady = new Map();
  const decide = (id, must) => mustBeReady.has(id) || mustBeReady.set(id, must);
  for (const task of plan?.tasks ?? []) {
    if (FINAL.has(tasks.find((line) => line.task_id === task.task_id)?.state)) continue;
    if (task.kind !== "person") decide(task.robot_id, true);
    else if (BRINGS_BACK.has(task.person?.step)) (task.person.about ?? []).forEach((id) => decide(id, false));
  }
  return [...mustBeReady].filter(([, must]) => must).map(([id]) => id);
}

/** The ids of the observations in a message that have a kept picture. */
export function picturesIn(value) {
  if (value === null || typeof value !== "object") return [];
  const own = value.has_picture === true && value.observation_id ? [value.observation_id] : [];
  return [...own, ...Object.values(value).flatMap(picturesIn)];
}

/** The line of an ended mission in the list of missions. */
export function summaryOf(log, state) {
  const first = log.find((row) => row.event === "mission_created") ?? log[0];
  const words = first.message?.words ?? "The mission of the play server.";
  const times = { started_at: first.at, ended_at: log.at(-1).at };
  return { schema: "hive.mission_summary/v1", mission_id: state.mission_id, words, ...times, end_reason: state.end.reason };
}

// The script has its own people. Whoever uses the app takes the place of the person who does the same line.
const NAME_FIELDS = new Set(["operator_name", "watcher_name", "by", "mode_by", "rearmed_by"]);
const TEXT_FIELDS = new Set(["words", "says", "text"]);

export function createNames() {
  const names = new Map();
  const inText = (text) => text.replace(/\b[A-Z][a-z]+\b/g, (word) => names.get(word) ?? word);
  function put(value, key) {
    if (typeof value === "string") {
      if (NAME_FIELDS.has(key)) return names.get(value) ?? value;
      return TEXT_FIELDS.has(key) ? inText(value) : value;
    }
    if (Array.isArray(value)) return value.map((item) => put(item, key));
    // The digest of a plan covers its words, so a plan is never changed.
    if (value === null || typeof value !== "object" || value.schema === "hive.plan/v1") return value;
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, put(v, k)]));
  }
  return {
    learn(scripted, typed) {
      for (const field of NAME_FIELDS) if (scripted?.[field] && typed?.[field]) names.set(scripted[field], typed[field]);
    },
    put,
  };
}

// A plain gray picture of 64 x 48 without a scene, so that nobody takes it for a camera picture.
export const GRAY_JPEG = Buffer.from(
  [
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDACgcHiMeGSgjISMtKygwPGRBPDc3PHtYXUlkkYCZlo+AjIqgtObDoKrarYqMyP/L2u71////m8H////6/+b9//j/wAALCAAwAEABAREA/8QA",
    "FAABAAAAAAAAAAAAAAAAAAAAAP/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AAAAAAAAAAAAAAAAA/9k=",
  ].join(""),
  "base64",
);

// ---- The packages of the robots

// The examples are of version 1, where no button has passed its test. The robots of the mission are live, so theirs have.
export function readPackages() {
  const packages = {};
  for (const id of ["rover-01", "mule-01", "drone-01"]) {
    const pkg = readJson(`package/examples/package--${id}.json`);
    for (const control of pkg.remote_control.controls) control.passed = true;
    packages[id] = pkg;
  }
  return packages;
}

export const sha256 = (bytes) => `sha256:${createHash("sha256").update(bytes).digest("hex")}`;

// RFC 8785 for messages without special numbers: sorted keys, no spaces.
export function canonical(value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${canonical(value[key])}`).join(",")}}`;
}

// ---- The pages of the addresses

// Each page names the address it travels to, so a body that belongs to another address is found out.
const PAGE_AT = [...schemas].flatMap(([id, schema]) => {
  const [, route] = /(?:^|from the app: )((?:POST|PUT) \/api\/\S+)$/.exec(schema["x-carrier"] ?? "") ?? [];
  return route ? [[new RegExp(`^${route.replace(/\{\w+\}|<\w+>/g, "[^/]+")}$`), id]] : [];
});
PAGE_AT.push([/^PUT \/api\/exec\/llm\/slots\/\w+$/, "hive.model_slot/v1"]);
PAGE_AT.push([/^POST \/api\/exec\/(mission|leases)\//, "hive.operator_act/v1"]);

// "POST /api/exec/views" -> "hive.view_request/v1", undefined for an address without a page for its body.
export const pageAt = (carrier) => PAGE_AT.find(([route]) => route.test(carrier))?.[1];
