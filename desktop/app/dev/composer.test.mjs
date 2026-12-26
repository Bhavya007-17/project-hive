// The Composer and the model settings of the play server: one run from the set-up to the live robot, and every refusal.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { example } from "../src/testing/fixtures.js";
import { createComposer } from "./composer.mjs";
import { createModels } from "./models.mjs";
import { checkPage } from "./pages.mjs";
import { pageAt, readPackages, sha256 } from "./script.mjs";

const RUN = "/api/composer/runs/c7";
let composer;
let latched;
let clock;

function open(onboarding) {
  composer?.close();
  composer = createComposer({ now: () => clock, packages: readPackages(), onboarding, isLatched: () => latched, speed: 10 });
}

function get(path) {
  const { status, body } = composer.handle({ method: "GET", path: `/api/composer/${path}` });
  for (const page of [body].flat()) checkPage(page);
  return status === 200 ? body : status;
}

function post(path, body) {
  checkPage(body, pageAt(`POST ${path}`));
  const answer = composer.handle({ method: "POST", path, body });
  checkPage(answer.body);
  return answer;
}

const run = () => get("runs/c7");
const code = (answer) => [answer.status, answer.body.code];
const command = (more) => post(`${RUN}/commands`, { schema: "hive.run_command/v1", by: "Bo", ...more });
const testCommand = (id, more) => post(`${RUN}/tests/${id}`, { schema: "hive.test_command/v1", by: "Bo", ...more });
const review = (more) => {
  const { bundle_hash, plan_hash } = get("runs/c7/bundle");
  return post(`${RUN}/review`, { schema: "hive.review_decision/v1", bundle_hash, plan_hash, by: "Bo", ...more });
};
const versions = () => [{ robot_id: "rover-01", version: 2, package_hash: get("robots/rover-01/versions/2/package.json").package_hash }];
const decide = (more) => post(`${RUN}/approval`, { schema: "hive.final_decision/v1", versions: versions(), by: "Bo", ...more });

beforeEach(() => {
  vi.useFakeTimers();
  latched = false;
  clock = 1798113700;
  open("picking_setup");
});
afterEach(() => composer.close());

describe("the live robots", () => {
  it("are three records with a package, gaps and one final approval each", () => {
    const robots = get("robots");
    expect(robots.map((r) => r.robot_id)).toEqual(["rover-01", "mule-01", "drone-01"]);
    for (const { robot_id, version, package_hash } of robots) {
      const pkg = get(`robots/${robot_id}/versions/${version}/package.json`);
      expect(pkg).toMatchObject({ robot_id, version, package_hash });
      expect(get(`robots/${robot_id}/gaps`).robot_id).toBe(robot_id);
      const [approval] = get("approvals").filter((a) => a.robot_id === robot_id);
      expect(approval).toMatchObject({ kind: "final", version, package_hash });
    }
    expect(get("robots/rover-01").run_id).toBe("c7");
  });

  it("answers 404 with words for what is not there", () => {
    for (const path of ["robots/arm-01", "robots/rover-01/versions/9/package.json", "runs/c1", "robots/mule-01/drift", "other"]) expect(get(path)).toBe(404);
    expect(composer.handle({ method: "GET", path: "/api/fleet" })).toBeNull();
  });

  it("has no address under a word that every object knows", () => {
    for (const path of ["runs/c7/constructor", "robots/rover-01/constructor", "robots/rover-01/toString"]) expect(get(path)).toBe(404);
    expect(composer.handle({ method: "POST", path: `${RUN}/constructor`, body: {} })).toBeNull();
  });
});

describe("one run, from the set-up to the live robot", () => {
  it("goes through the review, the held button, the failed grip and the last approval", () => {
    expect(run()).toMatchObject({ state: "picking_setup" });
    expect(code(command({ command: "pick_setup", setup_id: "none" }))).toEqual([409, "unknown_id"]);
    command({ command: "pick_setup", setup_id: run().setups[0].setup_id });
    expect(run().state).toBe("reviewing");
    expect(get("runs/c7/plan").plan_hash).toBe(run().plan_hash);

    review({ verdict: "approve" });
    expect(run()).toMatchObject({ state: "calibrating", now: { test_id: "streams" } });
    vi.advanceTimersByTime(400);
    expect(run()).toMatchObject({ waits_for: "start_button", now: { test_id: "base_motion" } });

    expect(code(testCommand("base_motion", { command: "start", watcher: "Bo" }))).toEqual([409, "no_watcher"]);
    testCommand("base_motion", { command: "start", watcher: "Kim" });
    expect(run().waits_for).toBe("person_step");
    expect(composer.button()).toBeUndefined();
    testCommand("base_motion", { command: "done", step: 1 });

    expect(composer.button()).toBe(run().now.hold_button);
    composer.hold(true);
    vi.advanceTimersByTime(900);
    composer.hold(false);
    vi.advanceTimersByTime(2000);
    expect(composer.button()).toBeDefined();
    composer.hold(true);
    vi.advanceTimersByTime(1000);
    expect(composer.button()).toBeUndefined();
    vi.advanceTimersByTime(400);
    expect(get("runs/c7/results").at(-1)).toMatchObject({ test_id: "base_motion", result: "passed", watcher: "Kim" });

    testCommand("pick_box", { command: "start", watcher: "Kim" });
    testCommand("pick_box", { command: "done", step: 1 });
    vi.advanceTimersByTime(400);
    expect(run().state).toBe("approving");
    expect(run().tests.map((t) => t.result)).toEqual(["passed", "passed", "failed", "deferred"]);

    const calibration = get("robots/rover-01/versions/2/calibration.json");
    expect(calibration.taken_away.map((t) => t.test_id)).toContain("pick_box");
    const speed = (v) => get(`robots/rover-01/versions/${v}/package.json`).limits.find((l) => l.id === "base.speed").max;
    expect([speed(1), speed(2)]).toEqual([0.3, 0.2]);

    const wrong = [{ ...versions()[0], package_hash: `sha256:${"0".repeat(64)}` }];
    expect(code(decide({ verdict: "approve", versions: wrong }))).toEqual([409, "stale_hash"]);
    decide({ verdict: "approve" });
    vi.advanceTimersByTime(400);
    expect(run().state).toBe("done");
    expect(get("robots/rover-01")).toMatchObject({ version: 2, state: "live" });
    expect(get("robots/rover-01").run_id).toBeUndefined();
    expect(get("approvals").at(-1)).toMatchObject({ kind: "final", version: 2, by: "Bo" });
  });

  it("runs a chosen test again before the last approval", () => {
    open("approving");
    decide({ verdict: "test_again", tests: ["pick_box"], says: "The box stood crooked." });
    expect(run()).toMatchObject({ state: "calibrating", waits_for: "start_button", now: { test_id: "pick_box" } });
  });

  it("can start again after it is closed", () => {
    const intake = example("onboarding", "intake--rover");
    expect(code(post("/api/composer/runs", intake))).toEqual([409, "run_open"]);
    command({ command: "close" });
    expect(run().state).toBe("closed");
    expect(code(command({ command: "resume" }))).toEqual([409, "wrong_state"]);
    expect(post("/api/composer/runs", intake).body).toMatchObject({ run_id: "c8", state: "picking_setup" });
    expect(get("runs").map((r) => r.run_id)).toEqual(["c8", "c7"]);
    expect(code(post("/api/composer/runs", { ...intake, robot_id: "mule-01" }))).toEqual([409, "wrong_state"]);
  });
});

describe("the review", () => {
  beforeEach(() => open("reviewing"));

  it("gets a new hash after an answer, so that the old page is stale", () => {
    const old = get("runs/c7/bundle");
    review({ verdict: "change", answers: [{ item_id: "q1", answer: "confirm" }] });
    const next = get("runs/c7/bundle");
    expect(next.questions).toHaveLength(old.questions.length - 1);
    expect(next.bundle_hash).not.toBe(old.bundle_hash);
    expect(run().plan_hash).toBe(next.plan_hash);
    expect(code(review({ verdict: "approve", bundle_hash: old.bundle_hash }))).toEqual([409, "stale_hash"]);
  });

  it("takes a margin only when it makes a limit stricter", () => {
    const margin = (value) => review({ verdict: "change", margins: [{ limit_id: "base.speed", value, unit: "m/s", says: "Slow." }] });
    expect(code(margin(0.5))).toEqual([409, "margin_loosens"]);
    expect(margin(0.15).status).toBe(200);
  });

  it("closes the run when it is rejected, with the reason", () => {
    review({ verdict: "reject", says: "Wrong robot." });
    expect(run()).toMatchObject({ state: "closed", says: "Bo rejected it: Wrong robot." });
  });
});

describe("a stop during the calibration", () => {
  beforeEach(() => {
    open("calibrating");
    vi.advanceTimersByTime(400);
    testCommand("base_motion", { command: "start", watcher: "Kim" });
  });

  it("suspends the run until a person goes on", () => {
    latched = true;
    composer.look();
    expect(run().state).toBe("suspended");
    latched = false;
    composer.look();
    expect(run().state).toBe("suspended");
    command({ command: "resume" });
    expect(run()).toMatchObject({ state: "calibrating", waits_for: "start_button" });
  });

  it("keeps the held button away from a stopped robot", () => {
    composer.close();
    latched = true;
    open("calibrating");
    vi.advanceTimersByTime(400);
    testCommand("base_motion", { command: "start", watcher: "Kim" });
    testCommand("base_motion", { command: "done", step: 1 });
    expect(run().waits_for).toBe("rearm");
    expect(composer.button()).toBeUndefined();
    latched = false;
    composer.look();
    expect(composer.button()).toBeDefined();
  });
});

it("shows the new code of the rover only while a run is open for it", () => {
  expect(get("robots/rover-01/drift")).toBe(404);
  open("reviewing");
  expect(get("robots/rover-01/drift")).toMatchObject({ robot_id: "rover-01", version: 1 });
});

it("takes a file only under its own hash", () => {
  const bytes = Buffer.from("meshes");
  const put = (hash) => composer.handle({ method: "PUT", path: `/api/composer/files/${hash}`, bytes });
  expect(put(sha256(bytes)).status).toBe(204);
  expect(code(put(sha256(Buffer.from("other"))))).toEqual([409, "bad_file"]);
});

describe("the model settings", () => {
  let mission;
  let models;
  const send = (method, path, body, query = {}) => {
    const answer = models.handle({ method, path: `/api/exec/llm/slots${path}`, body, query: new URLSearchParams(query) });
    for (const page of [answer.body ?? []].flat()) checkPage(page);
    return answer;
  };
  const slot = (job, robotId) => send("GET", "").body.find((s) => s.job === job && s.robot_id === robotId);
  beforeEach(() => {
    mission = undefined;
    models = createModels({ now: () => clock, missionState: () => mission });
  });

  it("saves a choice with a check, and never shows a key", () => {
    const { last_check: _check, key_present, ...old } = send("GET", "").body[0];
    const answer = send("PUT", `/${old.job}`, { ...old, model_id: "another-model" });
    expect(answer.body).toMatchObject({ model_id: "another-model", key_present, last_check: { passed: true, at: clock, model_id: "another-model" } });
    expect(slot(old.job, old.robot_id).model_id).toBe("another-model");
    expect(JSON.stringify(send("GET", "").body)).not.toMatch(/api_key|"key"/);
  });

  it("keeps the choice before when the check fails", () => {
    const { last_check: _check, key_present: _key, ...old } = send("GET", "").body[0];
    const answer = send("PUT", `/${old.job}`, { ...old, model_id: "fails" });
    expect([answer.status, answer.body.refusal]).toEqual([409, "check_failed"]);
    expect(slot(old.job, old.robot_id).model_id).toBe(old.model_id);
  });

  it("is locked while a mission runs, but a test is not", () => {
    const { last_check: _check, key_present: _key, ...old } = send("GET", "").body[0];
    const query = old.robot_id && { robot_id: old.robot_id };
    mission = "executing";
    expect(send("PUT", `/${old.job}`, old).body.refusal).toBe("wrong_state");
    expect(send("DELETE", `/${old.job}`, undefined, query).body.refusal).toBe("wrong_state");
    expect(send("POST", `/${old.job}/test`, undefined, query).status).toBe(200);
    mission = "suspended";
    expect(send("DELETE", `/${old.job}`, undefined, query).status).toBe(204);
    expect(slot(old.job, old.robot_id)).toBeUndefined();
    expect(send("POST", `/${old.job}/test`, undefined, query).body.refusal).toBe("wrong_state");
  });
});
