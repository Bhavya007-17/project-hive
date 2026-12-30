// Turns the "Add a robot" form into the fields of hive.intake/v1: checks them, then sends the files.
import { putFile } from "../api/composer.js";
import { label } from "../api/words.js";

const ROBOT_ID = /^[a-z]+-[0-9]{2}$/;
const COMMIT = /^[0-9a-f]{40}$/;
const MAC = /^([0-9a-f]{2}:){5}[0-9a-f]{2}$/;
const FIRMWARE = { autopilot: "the autopilot", version: "the version", build_target: "the build target", airframe: "the airframe" };

const clean = (text) => String(text ?? "").trim();

/** What Hive wants of a robot. A drone has parameters and a firmware version in place of code and a body file. */
export const requiredKinds = (hasFirmware) => (hasFirmware ? ["param_file"] : ["code", "urdf", "param_file", "deploy_config"]);

/** The wanted kinds that are neither handed in nor marked "not provided". */
export function unansweredKinds({ files, notProvided, hasFirmware }) {
  const answered = new Set([...files.map((entry) => entry.kind), ...notProvided]);
  return requiredKinds(hasFirmware).filter((kind) => !answered.has(kind));
}

function firmwareOf(firmware) {
  if (!firmware) return undefined;
  const filled = Object.fromEntries(Object.keys(FIRMWARE).map((name) => [name, clean(firmware[name])]));
  const missing = Object.keys(FIRMWARE).filter((name) => !filled[name]);
  // Nothing typed is a valid answer: the Composer makes a gap of it.
  if (missing.filter((name) => name !== "autopilot").length === 3) return undefined;
  if (missing.length) throw new Error(`The firmware needs ${missing.map((name) => FIRMWARE[name]).join(", ")} too.`);
  return filled;
}

function check({ id, files, address, pinned, radio }) {
  if (!ROBOT_ID.test(id)) throw new Error('The robot id has small letters, a dash and two digits, such as "rover-01".');
  if (!files.length) throw new Error("Add at least one file.");
  for (const { kind, file, path } of files) {
    if (!file && !clean(path)) throw new Error(`Choose a file or type a path for "${label("onboarding:input_kind", kind)}".`);
  }
  if (files.some((entry) => !entry.file)) {
    if (!address) throw new Error("Type the address of the repository.");
    if (!COMMIT.test(pinned)) throw new Error("The commit has 40 characters from 0 to 9 and a to f. A branch name or a short commit is not exact.");
  }
  if (radio && !MAC.test(radio)) throw new Error('The Wi-Fi address has six pairs, such as "2c:cf:67:0a:11:01".');
}

/**
 * files: [{ kind, file?: File, path?, xacroArgs?: [] }]. An entry with a file is sent first; the others are paths in the repository.
 * otherSources: undefined when nobody answered, [] when there is none. security: "none" or undefined.
 */
export async function buildIntake({ robotId, files, repo, commit, firmware, commandEntry, otherSources, notProvided = [], mac, security }) {
  const id = clean(robotId);
  const address = clean(repo);
  const pinned = clean(commit).toLowerCase();
  const radio = clean(mac).toLowerCase().replaceAll("-", ":");
  check({ id, files, address, pinned, radio });
  const board = firmwareOf(firmware);
  const entry = clean(commandEntry);

  const inputs = [];
  for (const { kind, file, path, xacroArgs } of files) {
    const args = kind === "urdf" ? (xacroArgs ?? []).map(clean).filter(Boolean) : [];
    const where = file ? { content_hash: await putFile(file), path: file.name } : { repo: address, commit: pinned, path: clean(path) };
    inputs.push({ kind, ...where, ...(args.length > 0 && { xacro_args: args }) });
  }

  const given = new Set(inputs.map((input) => input.kind));
  return {
    robot_id: id,
    inputs,
    not_provided: notProvided.filter((kind) => !given.has(kind)),
    ...(board && { firmware: board }),
    ...(entry && { command_entry: entry }),
    ...(security && { security }),
    ...(otherSources && { other_command_sources: otherSources.map(clean).filter(Boolean) }),
    ...(radio && { mac: radio }),
  };
}
