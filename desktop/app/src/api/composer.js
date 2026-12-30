// Requests to the Composer service: files, onboarding runs, the review, the tests and the final decision.
import { getClient } from "./client.js";
import { RequestError, request } from "./request.js";
import { requireName } from "./session.js";

const BASE = "/api/composer";
const FILES = ["package.json", "expected-graph.json", "calibration.json"];
const part = encodeURIComponent;

const get = (path, { signal } = {}) => request("GET", `${BASE}${path}`, { signal });

/** For the two routes where 404 means "there is none". */
async function getOrNull(path, options) {
  try {
    return await get(path, options);
  } catch (error) {
    if (error instanceof RequestError && error.status === 404) return null;
    throw error;
  }
}

/** The answer is the changed run. The lists are asked for again at once, so that every window sees it. */
async function postRun(path, body) {
  const run = await request("POST", `${BASE}/runs${path}`, { body });
  getClient().reload("composer");
  return run;
}

const filled = (list) => (list?.length ? list : undefined);

/** Drops the fields without a value: a page has no empty optional fields. */
const page = (fields) => Object.fromEntries(Object.entries(fields).filter(([, value]) => value !== undefined && value !== ""));

export const getGaps = (robotId, options) => get(`/robots/${part(robotId)}/gaps`, options);
export const getDrift = (robotId, options) => getOrNull(`/robots/${part(robotId)}/drift`, options);

export async function getFile(robotId, version, file, options) {
  if (!FILES.includes(file)) throw new Error(`The Composer has no file "${file}". It has: ${FILES.join(", ")}.`);
  return getOrNull(`/robots/${part(robotId)}/versions/${part(version)}/${file}`, options);
}

export async function putFile(file) {
  // Browsers offer crypto.subtle only on https and on localhost.
  if (!globalThis.crypto?.subtle) {
    throw new RequestError({
      kind: "failed",
      service: "composer",
      words: "This page cannot work out the hash of a file. Open the app on the Hive desktop itself.",
    });
  }
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  const hash = `sha256:${Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("")}`;
  await request("PUT", `${BASE}/files/${part(hash)}`, { body: file, as: "none", timeoutMs: 120000 });
  return hash;
}

export async function startRun(intake) {
  const by = await requireName();
  return postRun("", { ...intake, schema: "hive.intake/v1", by });
}

/** command: pick_setup | read_again | resume | close */
export async function sendRunCommand(runId, command, { setupId } = {}) {
  const by = await requireName();
  return postRun(`/${part(runId)}/commands`, page({ schema: "hive.run_command/v1", command, setup_id: setupId, by }));
}

export const getBundle = (runId, options) => get(`/runs/${part(runId)}/bundle`, options);
export const getTestPlan = (runId, options) => get(`/runs/${part(runId)}/plan`, options);

export async function sendReview(runId, { bundle, verdict, answers, margins, says }) {
  const by = await requireName();
  return postRun(
    `/${part(runId)}/review`,
    page({
      schema: "hive.review_decision/v1",
      bundle_hash: bundle.bundle_hash,
      plan_hash: bundle.plan_hash,
      verdict,
      answers: filled(answers),
      margins: filled(margins),
      says,
      by,
    }),
  );
}

/** command: start | done | cannot */
export async function sendTestCommand(runId, testId, { command, step, watcher, pilot }) {
  const by = await requireName();
  return postRun(
    `/${part(runId)}/tests/${part(testId)}`,
    page({ schema: "hive.test_command/v1", command, step, watcher, pilot, by }),
  );
}

export async function sendFinal(runId, { versions, verdict, tests, says }) {
  const by = await requireName();
  return postRun(
    `/${part(runId)}/approval`,
    page({ schema: "hive.final_decision/v1", versions, verdict, tests: filled(tests), says, by }),
  );
}

export const listApprovals = (options) => get("/approvals", options);
