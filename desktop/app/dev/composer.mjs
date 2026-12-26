// The Composer of the play server: the three live robots and one example run that adds rover-01 again.
import { canonical, readJson, readMission, sha256 } from "./script.mjs";

export const ONBOARDING = ["picking_setup", "reviewing", "calibrating", "approving"];
const ROBOT = "rover-01"; // the only robot with example files of a run
const OVER = ["done", "failed", "closed"];
const HELD_MS = 1000; // a held step is done after this time
const WORKS_MS = 400;

const example = (name) => readJson(`onboarding/examples/${name}.json`);
const refuse = (code, says, status = 409) => ({ status, body: { schema: "hive.composer_refusal/v1", code, says } });

/** isLatched(robotId): from the fleet. After each change of the fleet, call look(). speed 0 leaves out the waits. */
export function createComposer({ now, packages, onboarding = "picking_setup", isLatched = () => false, speed = 10, timers = globalThis }) {
  const records = readMission()[1].body;
  const plan = example("test_plan--rover");
  const setups = example("onboarding_run--pick-a-setup").setups;
  const sampleResults = [example("test_result--base-motion"), example("test_result--pick-failed")];
  const approvals = records.map((record, i) => ({
    ...example("robot_approval--final"), run_id: `c${i + 1}`, robot_id: record.robot_id, version: record.version,
    by: "Sam", at: record.changed_at, package_hash: record.package_hash,
  }));
  const older = []; // runs that are over
  let run = null;
  let bundle = null;
  let builds = 0;
  let approved = null; // the package of the version that a run made live
  let results = [];
  let watcher = null;
  let timer = null;
  let holdTimer = null;
  let wasLatched = isLatched(ROBOT);

  const record = (id) => records.find((r) => r.robot_id === id);
  const later = (ms, act) => void (timer = timers.setTimeout(act, speed === 0 ? 0 : ms));

  function halt() {
    timers.clearTimeout(timer);
    timers.clearTimeout(holdTimer);
    holdTimer = null;
  }

  function go(state, more = {}) {
    halt();
    const { schema, run_id, robot_id, plan_hash, tests } = run;
    run = { schema, run_id, robot_id, state, changed_at: now(), ...(plan_hash && { plan_hash }), ...(tests && { tests }), ...more };
    if (OVER.includes(state)) delete record(robot_id).run_id;
  }

  function open(run_id) {
    run = { schema: "hive.onboarding_run/v1", run_id, robot_id: ROBOT };
    bundle = null;
    results = [];
    record(ROBOT).run_id = run_id;
    go("picking_setup", { setups });
  }

  // ---- the review

  function build(questions) {
    builds += 1;
    bundle = { ...example("review_bundle--rover"), run_id: run.run_id, ...(questions && { questions }) };
    plan.run_id = run.run_id;
    if (builds > 1) {
      // A new hash tells the app that there is something new to load.
      plan.plan_hash = sha256(canonical({ ...plan, plan_hash: builds }));
      delete bundle.bundle_hash;
      bundle.plan_hash = plan.plan_hash;
      bundle.bundle_hash = sha256(canonical(bundle));
    }
    run.plan_hash = plan.plan_hash;
    go("reviewing");
  }

  function approve(kind, by, more = {}) {
    const { run_id, robot_id, bundle_hash, plan_hash, version } = bundle;
    const { schema, inputs } = approvals[0];
    approvals.push({ schema, kind, run_id, robot_id, version, by, at: now(), bundle_hash, plan_hash, inputs, ...more });
  }

  function review(body) {
    if (run.state !== "reviewing") return refuse("wrong_state", "Nothing waits for the first decision.");
    if (body.bundle_hash !== bundle.bundle_hash || body.plan_hash !== bundle.plan_hash) {
      return { status: 409, body: example("composer_refusal--stale") };
    }
    if (body.verdict === "reject") go("closed", { says: `${body.by} rejected it: ${body.says}` });
    if (body.verdict === "change") {
      const answered = (body.answers ?? []).map((a) => a.item_id);
      const unknown = answered.find((id) => !bundle.questions.some((q) => q.item_id === id));
      if (unknown) return refuse("unknown_id", `There is no question ${unknown}.`);
      for (const { limit_id, value, unit } of body.margins ?? []) {
        const limit = packages[ROBOT].limits.find((l) => l.id === limit_id);
        if (!limit) return refuse("unknown_id", `There is no limit ${limit_id}.`);
        if (value > limit.max) return refuse("margin_loosens", `${limit_id} is ${limit.max} ${unit} now. A margin may only make it stricter.`);
      }
      build(bundle.questions.filter((q) => !answered.includes(q.item_id)));
    }
    if (body.verdict === "approve") startTests(body.by);
    return null;
  }

  // ---- the tests

  const test = (id) => plan.tests.find((t) => t.test_id === id);
  const tries = (id) => results.filter((r) => r.test_id === id).length;

  function end(id, result, given) {
    const sample = structuredClone(given ?? sampleResults.find((r) => r.test_id === id && r.result === result) ?? {});
    const { says, step, recording, measured = [] } = sample;
    for (const value of measured) Object.assign(value.source, { run_id: run.run_id, captured_at: now() });
    const about = { schema: "hive.test_result/v1", run_id: run.run_id, test_id: id, try: tries(id) + 1, robot_id: ROBOT, result };
    const stood = watcher ?? sample.watcher;
    const more = { ...(says && { says }), ...(step && { step }), ...(stood && { watcher: stood }), ...(recording && { recording }) };
    results.push({ ...about, ...more, ended_at: now(), measured });
    run.tests = run.tests.map((t) => (t.test_id === id ? { test_id: id, result, ...(says && { says }) } : t));
    watcher = null;
    nextTest();
  }

  function startTests(by) {
    approve("review", by);
    run.tests = plan.tests.map(({ test_id }) => ({ test_id }));
    nextTest();
  }

  function nextTest() {
    const id = run.tests.find((t) => !t.result)?.test_id;
    if (!id) return go("approving");
    const { deferred, needs, tier } = test(id);
    if (deferred) return end(id, "deferred", { says: deferred.says });
    const missing = needs.find((need) => run.tests.find((t) => t.test_id === need).result !== "passed");
    if (missing) return end(id, "skipped", { says: `The test ${missing} has not passed.` });
    if (tier > 1) return go("calibrating", { waits_for: "start_button", now: { test_id: id, step: 1 } });
    go("calibrating", { now: { test_id: id, step: 1 } });
    return later(WORKS_MS, () => end(id, "passed"));
  }

  function enter(id, step) {
    const here = { test_id: id, step };
    const kind = test(id).steps[step - 1]?.kind;
    if (!kind) return end(id, "passed");
    if (kind === "person") return go("calibrating", { waits_for: "person_step", now: here });
    if (["move", "skill"].includes(kind) && isLatched(ROBOT)) return go("calibrating", { waits_for: "rearm", now: here });
    if (kind === "move") return go("calibrating", { now: { ...here, hold_button: `${run.run_id}-${id}-${tries(id) + 1}-${step}` } });
    go("calibrating", { now: here });
    return later(WORKS_MS, () => (kind === "skill" ? end(id, "failed") : enter(id, step + 1)));
  }

  function runTest(id, body) {
    if (!test(id)) return refuse("unknown_id", `There is no test ${id}.`);
    const { waits_for, now: here } = run;
    if (run.state !== "calibrating" || here?.test_id !== id) return refuse("wrong_state", "This test does not wait for you now.");
    if (body.command === "start") {
      if (waits_for !== "start_button") return refuse("waiting", "The test runs already or waits for something else.");
      if (!body.watcher || body.watcher === body.by) return refuse("no_watcher", "A second person stands at the physical stop. Give that name.");
      watcher = body.watcher;
      return enter(id, 1);
    }
    if (waits_for !== "person_step" || body.step !== here.step) return refuse("wrong_state", "This step does not wait for you now.");
    if (body.command === "done") return enter(id, here.step + 1);
    return end(id, "skipped", { says: `${body.by} could not do step ${here.step}.`, step: here.step });
  }

  function command(body) {
    if (OVER.includes(run.state)) return refuse("wrong_state", "This run is over. Add the robot again.");
    if (body.command === "close") return go("closed", { says: `Closed by ${body.by}.` });
    if (body.command === "resume" && run.state === "suspended") return nextTest();
    if (body.command !== "pick_setup" || run.state !== "picking_setup") return refuse("wrong_state", "The run is not in a state that allows this.");
    return setups.some((s) => s.setup_id === body.setup_id) ? build() : refuse("unknown_id", `There is no set-up ${body.setup_id}.`);
  }

  // ---- the calibrated version

  function calibration() {
    const taken_away = run.tests.filter((t) => t.result === "failed").flatMap((t) => test(t.test_id).skills.map((skill) => ({ skill, test_id: t.test_id })));
    return { ...example("calibration--rover"), run_id: run.run_id, measurements: results.flatMap((r) => r.measured), taken_away };
  }

  function calibrated() {
    const { version, limits } = calibration();
    const { package_hash: _old, ...pkg } = structuredClone(packages[ROBOT]);
    pkg.version = version;
    for (const { limit_id, new: max } of limits) pkg.limits.find((l) => l.id === limit_id).max = max;
    return { ...pkg, package_hash: sha256(canonical(pkg)) };
  }

  function decide(body) {
    if (run.state !== "approving") return refuse("wrong_state", "Nothing waits for the last decision.");
    const pkg = calibrated();
    const { version, package_hash } = pkg;
    if (!body.versions.every((v) => v.robot_id === ROBOT && v.version === version && v.package_hash === package_hash)) {
      return refuse("stale_hash", "This is not the version that was tested last. Load it again.");
    }
    if (body.verdict === "reject") go("closed", { says: `${body.by} rejected it: ${body.says ?? "no reason given"}` });
    if (body.verdict === "test_again") {
      if (!body.tests?.length || !body.tests.every(test)) return refuse("unknown_id", "Name the tests that run again.");
      run.tests = run.tests.map((t) => (body.tests.includes(t.test_id) ? { test_id: t.test_id } : t));
      nextTest();
    }
    if (body.verdict === "approve") {
      approve("final", body.by, { version, package_hash });
      go("starting");
      later(WORKS_MS, () => {
        approved = pkg;
        Object.assign(record(ROBOT), { version, package_hash, changed_at: now() });
        go("done");
      });
    }
    return null;
  }

  // ---- the addresses

  function file(id, version, name) {
    if (!record(id)) return null;
    const ready = id === ROBOT && ["approving", "starting", "done"].includes(run.state);
    const graph = example("expected_graph--rover");
    if (name === "expected-graph.json") return graph.robot_id === id && graph.version === version ? graph : null;
    if (name === "calibration.json") return ready && calibration().version === version ? calibration() : null;
    if (name !== "package.json") return null;
    return [packages[id], ready ? calibrated() : approved].find((pkg) => pkg?.robot_id === id && pkg.version === version);
  }

  function drift(id) {
    if (id !== ROBOT || onboarding === "picking_setup" || OVER.includes(run.state)) return null;
    return { ...example("drift_report--new-code"), version: record(id).version, found_at: record(id).changed_at };
  }

  // Calibration closes no gap of the example package, so both versions have the same.
  const gaps = (id) => record(id) && { schema: "hive.gap_report/v1", robot_id: id, version: record(id).version, gaps: packages[id].gaps };

  function get([kind, id, what, version, name]) {
    if (kind === "robots") {
      if (!id) return records;
      if (what === "versions") return file(id, Number(version), name);
      return what ? { __proto__: null, gaps, drift }[what]?.(id) : record(id);
    }
    if (kind !== "runs") return kind === "approvals" ? approvals : null;
    if (!id) return [run, ...older];
    if (id !== run.run_id) return what ? null : older.find((r) => r.run_id === id);
    return { __proto__: null, undefined: run, results, bundle, plan: bundle && plan }[what];
  }

  function add(body) {
    if (body.robot_id !== ROBOT) return refuse("wrong_state", `The play server has example files for ${ROBOT} only.`);
    if (!OVER.includes(run.state)) return refuse("run_open", `${ROBOT} already has the open run ${run.run_id}.`);
    older.unshift(run);
    return open(`c${Number(run.run_id.slice(1)) + 1}`);
  }

  function handle({ method, path, body, bytes }) {
    if (!path.startsWith("/api/composer/")) return null;
    const parts = path.slice("/api/composer/".length).split("/").map(decodeURIComponent);
    const [kind, id, what, testId] = parts;
    if (method === "GET") {
      const answer = get(parts);
      return answer ? { status: 200, body: answer } : refuse("unknown_id", "There is no such thing here.", 404);
    }
    if (method === "PUT" && kind === "files") {
      return sha256(bytes ?? "") === id ? { status: 204 } : refuse("bad_file", "The file does not have the hash in the address.");
    }
    if (method !== "POST" || kind !== "runs" || !body) return null; // every POST of the Composer has a page for its body
    if (id && id !== run.run_id) return refuse("unknown_id", `There is no open run ${id}.`);
    const act = { __proto__: null, undefined: add, commands: command, review, tests: (sent) => runTest(testId, sent), approval: decide }[what];
    return act ? (act(body) ?? { status: 200, body: run }) : null;
  }

  open("c7");
  if (onboarding !== "picking_setup") build();
  if (["calibrating", "approving"].includes(onboarding)) startTests("Sam");
  if (onboarding === "approving") for (const [id, result] of [["streams", "passed"], ["base_motion", "passed"], ["pick_box", "failed"]]) end(id, result);

  return {
    handle,
    robot: ROBOT,
    /** The held button that the calibration waits for, or undefined. */
    button: () => run.now?.hold_button,
    hold(pressed) {
      if (!pressed) {
        timers.clearTimeout(holdTimer);
        holdTimer = null;
      } else if (run.now?.hold_button && holdTimer === null) {
        const { test_id, step } = run.now;
        holdTimer = timers.setTimeout(() => enter(test_id, step + 1), HELD_MS);
      }
    },
    look() {
      const latched = isLatched(ROBOT);
      const pressed = latched && !wasLatched;
      wasLatched = latched;
      if (run.state !== "calibrating") return;
      if (pressed) go("suspended", { says: `${ROBOT} was stopped. Nothing starts until a person goes on.` });
      else if (!latched && run.waits_for === "rearm") enter(run.now.test_id, run.now.step);
    },
    close: halt,
  };
}
