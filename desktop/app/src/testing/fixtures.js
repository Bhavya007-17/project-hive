// Reads the shared examples and the mission lines for unit tests. Uses node:fs, so it is never bundled in the app.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const contracts = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../../contracts") + "/";
const readJson = (file) => JSON.parse(fs.readFileSync(contracts + file, "utf8"));
const clone = (value) => structuredClone(value);

let lines = null;
let cases = null;

export const example = (owner, file) => readJson(`${owner}/examples/${file.replace(/\.json$/, "")}.json`);

export function missionLines() {
  lines ??= fs
    .readFileSync(contracts + "mission/mission.jsonl", "utf8")
    .split("\n")
    .filter((line) => line.trim())
    .map((line) => JSON.parse(line));
  return lines;
}

export function caseLines(id) {
  cases ??= readJson("mission/cases.json");
  const found = cases.find((c) => c.id === id);
  if (!found) throw new Error(`There is no case "${id}". The cases are: ${cases.map((c) => c.id).join(", ")}.`);
  return found.lines;
}

function lineAt(n) {
  const found = missionLines().find((line) => line.n === n);
  if (!found) throw new Error(`The mission has no line ${n}.`);
  return found;
}

export const missionStateAt = (n) => clone(lineAt(n).body);

export const missionPlan = () => clone(lineAt(31).body.plan);

export function fleetStatus(change = {}) {
  const status = clone(lineAt(10).body);
  for (const [robotId, fields] of Object.entries(change)) {
    const robot = status.robots.find((r) => r.robot_id === robotId);
    if (!robot) throw new Error(`The fleet status has no robot "${robotId}".`);
    for (const [name, value] of Object.entries(fields)) {
      if (!robot[name]) throw new Error(`The fleet status has no field "${name}" for ${robotId}.`);
      robot[name].value = value;
    }
  }
  return status;
}

export const logEvents = () => missionLines().filter((line) => line.schema === "hive.log_event/v1").map((line) => clone(line.body));
