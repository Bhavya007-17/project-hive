// The pure model of the running mission, checked on the shared mission and its cases.
import { describe, expect, it } from "vitest";
import { margin, values } from "../api/words.js";
import { caseLines, fleetStatus, logEvents, missionPlan, missionStateAt } from "../testing/fixtures.js";
import {
  answeredBy,
  budgetLeft,
  deckHandoff,
  fleetIsOld,
  holderDone,
  newestProof,
  pictures,
  proofEvidence,
  robotsToRearm,
  stageStates,
  suspendCauses,
  taskRows,
  unknownCount,
} from "./liveModel.js";

const plan = missionPlan();
const tasksAt = (n) => missionStateAt(n).tasks;
const caseOf = (id, schema) => caseLines(id).filter((line) => line.schema === schema).map((line) => line.body);
const line = (task_id, state, more = {}) => ({ task_id, state, ...more });
const ready = { stop: "none", mode: "agent" };
const allReady = fleetStatus({ "rover-01": ready, "mule-01": ready, "drone-01": ready });

describe("taskRows", () => {
  it("keeps the order of the stages, tasks without a line, and lines without a task", () => {
    const rows = taskRows(plan, [line("t19", "running"), line("t99", "failed")]);
    expect(rows).toHaveLength(plan.tasks.length + 1);
    const stages = rows.slice(0, -1).map((row) => row.task.stage);
    expect(stages).toEqual([...stages].sort((a, b) => a - b));
    expect(rows.find((row) => row.task?.task_id === "t1").line).toBeNull();
    expect(rows.find((row) => row.task?.task_id === "t19").line.state).toBe("running");
    expect(rows.at(-1)).toEqual({ task: null, line: line("t99", "failed") });
  });

  it("works without a plan and without tasks", () => {
    expect(taskRows(null, [line("t1", "done")])).toEqual([{ task: null, line: line("t1", "done") }]);
    expect(taskRows(null, undefined)).toEqual([]);
  });
});

describe("newestProof", () => {
  const log = logEvents();
  const task = (id) => plan.tasks.find((entry) => entry.task_id === id);
  const doneLine = (id) => tasksAt(333).find((entry) => entry.task_id === id);

  it("takes the proof of the line first", () => {
    const proof = { checks: [] };
    expect(newestProof("t1", line("t1", "done", { proof }), log)).toBe(proof);
  });

  it("takes the last proof of the task from the log, and null when there is none", () => {
    const last = log.findLast((event) => event.event === "proof" && event.task_id === "t3").message;
    expect(newestProof("t3", null, log)).toEqual(last);
    expect(newestProof("t99", null, log)).toBeNull();
    expect(newestProof("t3", null, undefined)).toBeNull();
  });

  it("follows the shared mission: the proof of the goal, never the check before the start", () => {
    const verdict = (id) => newestProof(id, doneLine(id), log, task(id))?.verdict;
    expect(log.some((event) => event.event === "proof" && event.task_id === "t1")).toBe(true);
    expect(verdict("t1")).toBeUndefined();
    expect(verdict("t3")).toBe("unproven");
    expect(verdict("t15")).toBe("proved");
  });

  it("leaves out a proof of what had to be true before, and one of an older attempt", () => {
    const wanted = task("t1").success[0];
    const other = { event: "proof", task_id: "t1", message: { attempt_id: "a", checks: [{ check: { pred: "wifi_ok", args: [] } }] } };
    expect(newestProof("t1", null, [other], task("t1"))).toBeNull();
    const old = { event: "proof", task_id: "t1", message: { attempt_id: "a", checks: [{ check: wanted }] } };
    expect(newestProof("t1", line("t1", "running", { attempt_id: "b" }), [old], task("t1"))).toBeNull();
    expect(newestProof("t1", line("t1", "running", { attempt_id: "a" }), [old], task("t1"))).toBe(old.message);
  });

  it("does not show the first proof of a person step while a new plan asks for that step again", () => {
    const pilot = task("t2");
    const proof = (words) => ({ event: "proof", task_id: "t2", message: { attempt_id: "a", words, checks: [{ check: pilot.success[0] }] } });
    const decided = (decision) => ({ event: "plan_approved", message: { decision } });
    const first = [decided("approve"), proof("first")];
    expect(newestProof("t2", line("t2", "running"), [...first, decided("approve")], pilot)).toBeNull();
    expect(newestProof("t2", line("t2", "running"), [...first, decided("reject")], pilot).words).toBe("first"); // the old plan goes on
    expect(newestProof("t2", line("t2", "running"), [...first, decided("approve"), proof("second")], pilot).words).toBe("second");
    expect(newestProof("t2", line("t2", "done"), [...first, decided("approve")], pilot).words).toBe("first"); // the new plan leaves it out
  });
});

describe("stageStates", () => {
  const states = (tasks) => stageStates(plan, tasks).map((entry) => entry.state);
  const ids = (stage) => plan.tasks.filter((task) => task.stage === stage).map((task) => task.task_id);

  it("follows the shared mission from the start to the end", () => {
    expect(states(tasksAt(33))).toEqual(["waiting", "waiting", "waiting", "waiting"]);
    expect(states(tasksAt(77)).slice(0, 3)).toEqual(["done", "running", "waiting"]);
    expect(states(tasksAt(333))).toEqual(["done", "done", "done", "done"]);
  });

  it("is running between two tasks, and shows a failed or interrupted stage", () => {
    const [first, second] = ids(2);
    expect(states([line(first, "done")])[1]).toBe("running");
    expect(states([line(first, "done"), line(second, "failed")])[1]).toBe("failed");
    expect(states([line(first, "done"), line(second, "interrupted")])[1]).toBe("interrupted");
  });

  it("counts a failed look as finished when its spare look is done", () => {
    const small = {
      stages: [{ stage: 1, words: "Find" }],
      tasks: [
        { task_id: "t1", stage: 1 },
        { task_id: "t2", stage: 1, only_if_unproven: "t1" },
        { task_id: "t3", stage: 1, only_if_unproven: "t2" },
      ],
    };
    expect(stageStates(small, [line("t1", "failed"), line("t2", "failed"), line("t3", "done")])[0]).toMatchObject({ state: "done", finished: 3 });
    expect(stageStates(small, [line("t1", "failed"), line("t2", "failed"), line("t3", "failed")])[0].state).toBe("failed");
  });

  it("is not failed while the look planned for an unproven task is still to come", () => {
    const { tasks } = caseOf("two-boxes-fit", "hive.mission_state/v1").find((state) => state.tasks.some((entry) => entry.state === "failed"));
    const stage = (change) => stageStates(plan, tasks.map((entry) => ({ ...entry, ...change(entry) })))[1].state;
    expect(stage(() => ({}))).toBe("running");
    expect(stage((entry) => (entry.state === "waiting" ? { state: "interrupted" } : {}))).toBe("interrupted"); // STOP ALL
    expect(stage((entry) => (entry.state === "failed" ? { reason: "MOTOR_FAULT" } : {}))).toBe("failed"); // no look follows that
    const looked = new Set(["t6", "t7"]);
    expect(stage((entry) => (looked.has(entry.task_id) ? { state: "failed", reason: "PROOF_FAILED" } : {}))).toBe("failed"); // the last ones
  });

  it("does not call a stage done that the end of the mission cut off", () => {
    const over = { t1: "done", t2: "done", t3: "done", t8: "done" };
    const ended = plan.tasks.map(({ task_id }) => line(task_id, over[task_id] ?? "skipped", task_id === "t3" ? { proof: { verdict: "unproven" } } : {}));
    expect(stageStates(plan, ended).map(({ state, finished }) => [state, finished])).toEqual([["done", 1], ["interrupted", 3], ["waiting", 0], ["waiting", 0]]);
    const proved = ended.map((entry) => (entry.task_id === "t3" ? { ...entry, proof: { verdict: "proved" } } : entry));
    expect(stageStates(plan, proved)[1]).toMatchObject({ state: "done", finished: 7 }); // nobody needed the other looks
  });

  it("is empty without a plan", () => expect(stageStates(null, tasksAt(33))).toEqual([]));
});

describe("the deck", () => {
  const grant = { grant_id: "g1", resource: "mule_deck", robot_id: "rover-01", holder: "m1-t15-a1" };

  it("collects the tasks of the loading, with the holder", () => {
    const { tasks, holder } = deckHandoff(plan, tasksAt(286), [grant]);
    expect(tasks.map((row) => row.task.task_id)).toEqual(["t13", "t14", "t15"]);
    expect(holder).toBe(grant);
    expect(deckHandoff(plan, tasksAt(286), undefined).holder).toBeNull();
  });

  it("is the deck task alone when it is part of no handoff, and null when no task needs the deck", () => {
    const alone = { stages: [], tasks: [{ task_id: "t1", stage: 1, needs: ["mule_deck"] }] };
    expect(deckHandoff(alone, [], []).tasks).toHaveLength(1);
    expect(deckHandoff({ tasks: [{ task_id: "t1", stage: 1 }] }, [], [])).toBeNull();
    expect(deckHandoff(null, [], [grant])).toBeNull();
  });

  it.each([
    ["submitted", false],
    ["working", false],
    ["input_required", false],
    ["completed", true],
    ["failed", true],
    ["rejected", true],
    ["canceled", true],
    ["unknown", true],
  ])("a holder whose attempt is %s is over: %s", (attempt_state, over) => {
    expect(holderDone(grant, [line("t15", "running", { attempt_id: grant.holder, attempt_state })])).toBe(over);
  });

  it("knows every attempt state of the list", () => {
    expect(values("executive:attempt_state")).toHaveLength(8);
    expect(holderDone(grant, undefined)).toBe(true);
  });
});

describe("robotsToRearm", () => {
  const small = (...tasks) => ({ stages: [], tasks: tasks.map((task, i) => ({ task_id: `t${i + 1}`, stage: 1, ...task })) });
  const person = (step, ...about) => ({ kind: "person", person: { step, about } });

  it("lists the stopped robots of unfinished tasks, and nobody when all are ready", () => {
    const tasks = tasksAt(286).map((entry) => (entry.state === "done" || entry.state === "skipped" ? entry : { ...entry, state: "interrupted" }));
    const left = robotsToRearm(plan, tasks, fleetStatus());
    expect(left.length).toBeGreaterThan(0);
    expect(left[0]).toMatchObject({ stop: "confirmed" });
    expect(robotsToRearm(plan, tasks, allReady)).toEqual([]);
  });

  it("asks for nothing for a robot whose tasks are over", () => {
    for (const state of ["done", "skipped"]) expect(robotsToRearm(small({ robot_id: "rover-01" }), [line("t1", state)], fleetStatus())).toEqual([]);
  });

  it("names a robot that is driven by hand, that is unknown, or that the fleet does not list", () => {
    const need = (id, fleet) => robotsToRearm(small({ robot_id: id }), [], fleet);
    expect(need("drone-01", fleetStatus({ "drone-01": { stop: "none", mode: "pilot" } }))).toEqual([{ robotId: "drone-01", stop: "none", mode: "pilot" }]);
    expect(need("drone-01", fleetStatus({ "drone-01": { stop: "unknown", mode: "agent" } }))).toHaveLength(1);
    expect(need("arm-01", allReady)).toEqual([{ robotId: "arm-01", stop: undefined, mode: undefined }]);
    expect(need("rover-01", null)).toHaveLength(1);
  });

  it.each(["place_robot", "swap_battery"])("does not ask for a robot that a coming %s brings in", (step) => {
    const plan2 = small(person(step, "mule-01"), { robot_id: "mule-01" });
    expect(robotsToRearm(plan2, [line("t1", "waiting")], fleetStatus())).toEqual([]);
    expect(robotsToRearm(plan2, [line("t1", "interrupted")], fleetStatus())).toEqual([]);
    expect(robotsToRearm(plan2, [line("t1", "done")], fleetStatus())).toHaveLength(1);
  });

  it("asks for a robot whose own task comes before the step that brings it in again", () => {
    const plan2 = small({ robot_id: "drone-01" }, person("swap_battery", "drone-01"), { robot_id: "drone-01" });
    const asked = (...lines) => robotsToRearm(plan2, lines, fleetStatus()).map((r) => r.robotId);
    expect(asked(line("t1", "interrupted"), line("t2", "interrupted"), line("t3", "interrupted"))).toEqual(["drone-01"]);
    expect(asked(line("t1", "done"), line("t2", "interrupted"), line("t3", "interrupted"))).toEqual([]);
    expect(asked(line("t1", "done"), line("t2", "done"), line("t3", "interrupted"))).toEqual(["drone-01"]);
  });

  it("asks for the drone and the rover after a stop during the search, and not for the mule that a person places later", () => {
    const stopped = plan.tasks.map((task) => line(task.task_id, ["t1", "t2", "t3"].includes(task.task_id) ? "done" : "interrupted"));
    expect(robotsToRearm(plan, stopped, fleetStatus()).map((r) => r.robotId)).toEqual(["drone-01", "rover-01"]);
  });

  it("asks for the drone before pilot_ready when it has work after it, because that step brings no robot in", () => {
    const steps = values("executive:person_step").map((entry) => entry.value);
    for (const step of steps.filter((value) => !["place_robot", "swap_battery"].includes(value))) {
      const about = person(step, "drone-01", "obj-0007");
      expect(robotsToRearm(small(about, { robot_id: "drone-01" }), [], fleetStatus()).map((r) => r.robotId)).toEqual(["drone-01"]);
      expect(robotsToRearm(small(about), [], fleetStatus())).toEqual([]); // the Executive asks only for robots with work of their own
    }
  });

  it("asks for the robot of a failed task until something has settled the failure", () => {
    const plan2 = small({ robot_id: "mule-01" });
    const failed = [line("t1", "failed", { attempt_id: "m12.r1.t1.a2", reason: "SAFETY_STOP" })];
    const asked = (log) => robotsToRearm(plan2, failed, fleetStatus(), log).map((r) => r.robotId);
    const sent = (attempt_id) => ({ event: "dispatch_intent", message: { attempt_id } });
    const recovery = (task_id) => ({ event: "recovery", task_id });
    const first = [sent("m12.r1.t1.a1"), recovery("t1"), sent("m12.r1.t1.a2")];
    expect(asked(undefined)).toEqual(["mule-01"]);
    expect(asked(first)).toEqual(["mule-01"]); // that row settled the attempt before
    expect(asked([...first, recovery("t2"), { event: "recovery" }])).toEqual(["mule-01"]);
    expect(asked([...first, recovery("t1")])).toEqual([]);
  });
});

describe("why the mission is suspended", () => {
  const waiting = (...ids) => ids.map((robotId) => ({ robotId, stop: "confirmed" }));

  it.each(["stop-all", "wifi-gap", "agent-restart", "executive-restart", "pilot-takes-over", "model-silent"])("case %s", (id) => {
    const mission = caseOf(id, "hive.mission_state/v1").find((state) => state.state === "suspended");
    const upTo = caseOf(id, "hive.log_event/v1").filter((event) => event.seq <= mission.last_event);
    const causes = suspendCauses(mission, upTo, []);
    expect(causes[0].cause).toBe(mission.suspend_cause);
    if (id === "stop-all") expect(causes).toEqual([{ cause: "stop_all", robots: [] }]);
    if (id === "wifi-gap") expect(causes[0].robots).toEqual(["rover-01"]);
  });

  it("keeps a later cause and forgets those from before the last Resume", () => {
    const row = (event, cause, robot_id) => ({ mission_id: "m1", event, cause, robot_id });
    const log = [row("suspended", "manual", "drone-01"), row("resume_requested"), row("suspended", "stop_all"), row("stop_seen", "link_lost", "mule-01")];
    expect(suspendCauses({ mission_id: "m1", suspend_cause: "stop_all" }, log, waiting("mule-01"))).toEqual([
      { cause: "stop_all", robots: [] },
      { cause: "link_lost", robots: ["mule-01"] },
    ]);
    expect(suspendCauses({ mission_id: "m1" }, undefined, [])).toEqual([]);
  });

  it("leaves out the stop of a robot that nobody waits for", () => {
    const row = (event, cause, robot_id) => ({ mission_id: "m1", event, cause, robot_id });
    const log = [row("suspended", "stop_all"), row("stop_seen", "physical_stop", "mule-01"), row("stop_seen", "link_lost", "drone-01")];
    expect(suspendCauses({ mission_id: "m1", suspend_cause: "stop_all" }, log, waiting("drone-01"))).toEqual([
      { cause: "stop_all", robots: [] },
      { cause: "link_lost", robots: ["drone-01"] },
    ]);
  });

  it("forgets the stop of a robot that was re-armed since", () => {
    const row = (event, cause, robot_id) => ({ mission_id: "m1", event, cause, robot_id });
    const swapped = [row("stop_seen", "link_lost", "drone-01"), row("rearm_seen", undefined, "drone-01")];
    const log = [...swapped, row("stop_seen", "link_lost", "mule-01"), row("suspended", "stop_all"), row("stop_seen", "stop_all", "drone-01")];
    expect(suspendCauses({ mission_id: "m1", suspend_cause: "stop_all" }, log, waiting("drone-01", "mule-01"))).toEqual([
      { cause: "stop_all", robots: [] },
      { cause: "link_lost", robots: ["mule-01"] },
    ]);
    const again = [...swapped, row("stop_seen", "link_lost", "drone-01")]; // lost once more after the re-arm
    const now = suspendCauses({ mission_id: "m1", suspend_cause: "manual" }, again, waiting("drone-01"));
    expect(now[1]).toEqual({ cause: "link_lost", robots: ["drone-01"] });
  });

  it("counts the unknown results", () => {
    expect(unknownCount([line("t1", "interrupted", { attempt_state: "unknown" }), line("t2", "done", { attempt_state: "completed" })])).toBe(1);
    expect(unknownCount(undefined)).toBe(0);
  });
});

describe("small answers", () => {
  it("says who decided for every value of the list", () => {
    const by = (decided_by) => answeredBy({ decided_by, operator_name: decided_by === "lead" ? "Sam" : undefined });
    const all = Object.fromEntries(values("executive:answered_by").map(({ value }) => [value, by(value)]));
    expect(all).toEqual({ code: "code", model: "model", lead: "Sam", envelope: "code" });
  });

  it("reads the answer inside the event, and says nothing when nobody is named", () => {
    expect(answeredBy({ message: { answered_by: "lead", operator_name: "Ana" } })).toBe("Ana");
    expect(answeredBy({ decided_by: "lead" })).toBe("the lead");
    expect(answeredBy({})).toBeNull();
    expect(answeredBy(null)).toBeNull();
  });

  it("calls the fleet status old after the limit for telemetry", () => {
    const fleet = fleetStatus();
    const limit = margin("M-age-telemetry").start;
    expect(fleetIsOld(fleet, fleet.sent_at + limit)).toBe(false);
    expect(fleetIsOld(fleet, fleet.sent_at + limit + 0.1)).toBe(true);
    expect(fleetIsOld(null, 0)).toBe(true);
  });

  it("finds the budget for every class that has one in the mission", () => {
    const budgets = ["M-budget-look-repeat", "M-budget-reorder", "M-budget-look-again"].map((id, left) => ({ margin: id, left }));
    const found = values("executive:recovery_class").map(({ value }) => [value, budgetLeft(value, budgets)?.margin]);
    expect(Object.fromEntries(found.filter(([, id]) => id))).toEqual({
      world_changed: "M-budget-look-repeat",
      busy: "M-budget-reorder",
      unknown_outcome: "M-budget-look-again",
    });
    expect(budgetLeft("busy", undefined)).toBeNull();
  });
});

describe("evidence for the picture dialog", () => {
  it("has each observation once, says where a state was read, and adds the pictures of an objection", () => {
    const seen = { observation_id: "o1", robot_id: "drone-01", sensor: "down_camera", captured_at: 5, has_picture: true };
    const proof = {
      checks: [
        { evidence: [seen, { state_read: "gripper.gap_m", robot_id: "rover-01", sensor: "gripper", captured_at: 6 }] },
        { evidence: [seen, { world_answer: "w1", robot_id: "rover-01", sensor: "lidar", captured_at: 7 }] },
      ],
      objection: { model: "x", words: "no", observation_ids: ["o2"] },
    };
    const found = proofEvidence(proof);
    expect(found).toHaveLength(4);
    expect(found[0]).toMatchObject({ observationId: "o1", sensor: "down camera", hasPicture: true, capturedAt: 5 });
    expect(found[1]).toMatchObject({ hasPicture: false, words: "Read from gripper.gap_m." });
    expect(found[2].words).toBe("Answer of the shared map: w1.");
    expect(found[3]).toMatchObject({ observationId: "o2", hasPicture: true });
    expect(pictures(undefined)).toEqual([]);
  });

  it("has a picture once when a judge model objects to evidence of the proof itself", () => {
    const seen = { observation_id: "o1", robot_id: "drone-01", sensor: "color", captured_at: 5 };
    const found = proofEvidence({ checks: [{ evidence: [seen] }], objection: { model: "x", words: "no", observation_ids: ["o1", "o2"] } });
    expect(found.map((entry) => entry.observationId)).toEqual(["o1", "o2"]);
    expect(found[0]).toMatchObject({ robotId: "drone-01", sensor: "color", hasPicture: true });
  });
});
