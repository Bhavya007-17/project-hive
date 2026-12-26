// The Executive of the play server: the state after the played lines, and what each button of the person does.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMissionState } from "./missionState.mjs";
import { checkPage } from "./pages.mjs";
import { createPlayer } from "./player.mjs";
import { httpOf, listCases, loadScript } from "./script.mjs";

let mission;
let player;
let events;
let notReady;
let acts = 0;

function open(caseId = null) {
  const { lines, epoch } = loadScript({ caseId });
  events = [];
  notReady = [];
  player = createPlayer({ lines, epoch, speed: 0, onLine: (line, { body } = {}) => mission.apply(line, { body: body ?? line.body }) });
  mission = createMissionState({ now: () => player.now(), script: player, notReady: () => notReady, onEvent: (row) => events.push(row) });
  player.start();
  vi.runAllTimers();
}

function send(method, path, body) {
  const answer = mission.handle({ method, path, body });
  if (answer.body?.schema) checkPage(answer.body);
  vi.runAllTimers();
  return answer;
}

const act = (what, more = {}) => {
  acts += 1;
  return send("POST", `/api/exec/${what}`, checkPage({ schema: "hive.operator_act/v1", act_id: `act-${acts}`, operator_name: "Sam", ...more }));
};

// Does the line that waits, as the app does it.
function person() {
  const { carrier, body } = player.waiting();
  const { method, path } = httpOf(carrier);
  if (path.startsWith("/api/exec/")) return send(method, path, body);
  player.accept(method, path, body);
  vi.runAllTimers();
  return null;
}

function runTo(test) {
  for (let i = 0; i < 40 && !test(mission.state()); i += 1) person();
  expect(test(mission.state())).toBe(true);
}
const runToState = (name) => runTo((s) => s.state === name);
const taskState = (id) => mission.state().tasks.find((task) => task.task_id === id);
const refused = (answer) => [answer.status, answer.body.refusal];

beforeEach(() => {
  vi.useFakeTimers();
  open();
});

describe("the good mission", () => {
  it("has no mission at first", () => {
    const { status, body } = send("GET", "/api/exec/state");
    expect(status).toBe(200);
    expect(body).toMatchObject({ last_event: 0, grants: [] });
    expect(body.state).toBeUndefined();
    expect(send("GET", "/api/exec/missions").body).toEqual([]);
  });

  it("starts with the goal of the person, and refuses a second one", () => {
    const { body } = player.waiting();
    expect(send("POST", "/api/exec/missions", body).status).toBe(201);
    expect(mission.state().mission_id).toBeTruthy();
    expect(refused(send("POST", "/api/exec/missions", { ...body, request_id: "req-second" }))).toEqual([409, "mission_running"]);
  });

  it("holds the whole plan while it waits for the approval, and after it", () => {
    runToState("awaiting_approval");
    expect(mission.state().plan.tasks).toHaveLength(19);
    person();
    expect(mission.state().state).toBe("executing");
    expect(mission.state().plan.tasks).toHaveLength(19);
  });

  it("ends with every task done or skipped, no grant left, and one line in the list of missions", () => {
    runToState("ended");
    expect(new Set(mission.state().tasks.map((task) => task.state))).toEqual(new Set(["done", "skipped"]));
    expect(mission.state()).toMatchObject({ grants: [], end: { reason: "done" } });
    const [line] = send("GET", "/api/exec/missions").body;
    checkPage(line);
    expect(line.mission_id).toBe(mission.state().mission_id);
    expect(refused(act("mission/suspend"))).toEqual([409, "wrong_state"]);
  });
});

it.each([null, ...listCases().map((c) => c.id)])("keeps the state and the log on their pages, without a gap: %s", (caseId) => {
  open(caseId);
  while (player.waiting()) {
    person();
    if (mission.state().state) checkPage(mission.state());
  }
  mission.log().forEach((row) => checkPage(row));
  expect(mission.log().map((row) => row.seq)).toEqual(mission.log().map((_, i) => i + 1));
  expect(mission.state().last_event).toBe(mission.log().length);
  expect(events).toEqual(mission.log());
});

describe("the state after a case", () => {
  const end = (caseId) => {
    open(caseId);
    while (player.waiting()) person();
    return mission.state();
  };

  it("goes on with plan version 2 after STOP ALL", () => {
    expect(end("stop-all")).toMatchObject({ state: "executing", plan: { plan_version: 2 } });
    expect(taskState("t13").state).toBe("done");
  });

  it("gives the reason when no red box is there", () => {
    expect(end("nothing-red")).toMatchObject({ state: "ended", end: { reason: "object_not_found" } });
    expect(taskState("t3")).toMatchObject({ state: "failed", reason: "OBJECT_NOT_FOUND" });
  });

  it("adds the repeated tasks after two empty grips", () => {
    end("grip-fails");
    expect(["t20", "t21", "t22"].map((id) => taskState(id).state)).toEqual(["done", "done", "done"]);
  });

  it("shows no old proof when a new plan asks the pilot again", () => {
    open("battery-low");
    runTo((s) => s.plan?.plan_version === 2 && taskState("t2").state === "running");
    expect(events.some((row) => row.event === "proof" && row.task_id === "t2")).toBe(true);
    expect(taskState("t2")).toEqual({ task_id: "t2", state: "running" });
    person();
    expect(taskState("t2")).toMatchObject({ state: "done", proof: { verdict: "proved", attempt_id: "m12.r2.t2.a1" } });
  });
});

describe("the plan", () => {
  beforeEach(() => runToState("awaiting_approval"));
  const decide = (more) => {
    const { plan_version, digest, mission_id } = mission.state().plan;
    const body = { schema: "hive.approval/v1", mission_id, plan_version, digest, decision: "approve", operator_name: "Bo", at: player.now(), ...more };
    return send("POST", "/api/exec/mission/approval", body);
  };

  it("is approved in the name of the person who presses", () => {
    expect(decide().status).toBe(200);
    expect(mission.log().find((row) => row.event === "plan_approved").operator_name).toBe("Bo");
  });

  it("is not approved with the digest of another version", () => {
    const answer = decide({ digest: "0".repeat(64) });
    expect(refused(answer)).toEqual([409, "plan_changed"]);
    expect(answer.body.plan_version).toBe(mission.state().plan.plan_version);
    expect(mission.state().state).toBe("awaiting_approval");
  });

  it("ends the mission when it is rejected", () => {
    decide({ decision: "reject", words: "Not today." });
    expect(mission.state()).toMatchObject({ state: "ended", end: { reason: "plan_rejected" } });
    checkPage(mission.state());
    expect(refused(decide())).toEqual([409, "wrong_state"]);
  });
});

describe("suspend and resume", () => {
  beforeEach(() => runToState("executing"));

  it("stops the script and puts everything back", () => {
    const before = mission.state().tasks.map((task) => task.state);
    act("mission/suspend");
    expect(mission.state()).toMatchObject({ state: "suspended", suspend_cause: "lead_hold" });
    checkPage(mission.state());
    expect(events.at(-1)).toMatchObject({ event: "suspended", operator_name: "Sam" });
    act("mission/resume");
    expect(mission.state().state).toBe("executing");
    expect(mission.state().suspend_cause).toBeUndefined();
    expect(mission.state().tasks.map((task) => task.state)).toEqual(before);
    expect(events.at(-1).event).toBe("resume_requested");
  });

  it("does not go on while a robot is not ready, and says which", () => {
    mission.suspend({ cause: "robot_stop", robotId: "rover-01", words: "rover-01 was stopped by Sam.", name: "Sam" });
    expect(mission.state()).toMatchObject({ state: "suspended", suspend_robot_id: "rover-01" });
    notReady = ["Re-arm rover-01 first."];
    const answer = act("mission/resume");
    expect(refused(answer)).toEqual([409, "robot_not_ready"]);
    expect(answer.body.words).toBe("Re-arm rover-01 first.");
    notReady = [];
    expect(act("mission/resume").status).toBe(200);
  });

  it("does an act once, also when its request comes twice", () => {
    act("mission/suspend", { act_id: "act-suspend" });
    act("mission/resume", { act_id: "act-resume" });
    const before = mission.log().length;
    act("mission/suspend", { act_id: "act-suspend" });
    expect(act("mission/resume", { act_id: "act-resume" }).status).toBe(200);
    expect(mission.state().state).toBe("executing");
    expect(mission.log()).toHaveLength(before);
  });

  it("suspends only once", () => {
    expect(mission.suspend({ cause: "robot_stop", words: "One." })).toBe(true);
    expect(mission.suspend({ cause: "robot_stop", words: "Two." })).toBe(false);
    expect(refused(act("mission/resume"))).toEqual([200, undefined]);
    expect(refused(act("mission/resume"))).toEqual([409, "wrong_state"]);
  });

  it("ends the mission from the suspended state, with the end checklist", () => {
    act("mission/suspend");
    act("mission/end");
    expect(mission.state()).toMatchObject({ state: "ended", end: { reason: "ended_by_lead" }, grants: [] });
    expect(mission.state().end.points.find((p) => p.result === "needs_person")).toMatchObject({ point: "arena_handed_back" });
    checkPage(mission.state());
    checkPage(send("GET", "/api/exec/missions").body[0]);
  });
});

describe("the steps of a person", () => {
  it("are done only while they wait", () => {
    runTo((s) => s.tasks?.some((t) => t.state === "running" && s.plan.tasks.find((p) => p.task_id === t.task_id).kind === "person"));
    const { path } = httpOf(player.waiting().carrier);
    const id = path.split("/").at(-2);
    expect(refused(act("mission/steps/t19/done"))).toEqual([409, "wrong_state"]);
    expect(send("POST", path, player.waiting().body).status).toBe(200);
    expect(taskState(id).state).toBe("done");
  });

  it("suspend the mission when the person cannot do them", () => {
    runTo((s) => s.tasks?.some((t) => t.state === "running" && s.plan.tasks.find((p) => p.task_id === t.task_id).kind === "person"));
    const id = httpOf(player.waiting().carrier).path.split("/").at(-2);
    act(`mission/steps/${id}/cannot`, { words: "The box is glued." });
    expect(mission.state()).toMatchObject({ state: "suspended", suspend_cause: "person_step" });
    expect(events.at(-1).words).toContain("The box is glued.");
  });
});

describe("rights and pictures", () => {
  it("frees the deck only when the robot no longer works with it", () => {
    const { lines } = loadScript();
    const plain = createMissionState({ now: () => 1000, script: player });
    const playTo = (test) => {
      while (lines.length && !test(plain.state())) plain.apply(lines.shift());
    };
    const release = () =>
      plain.handle({ method: "POST", path: "/api/exec/leases/mule_deck/release", body: { schema: "hive.operator_act/v1", operator_name: "Sam" } });
    const holder = (s) => {
      const grant = s.grants.find((g) => g.resource === "mule_deck");
      return grant && s.tasks.find((task) => task.attempt_id === grant.holder)?.attempt_state;
    };

    playTo((s) => holder(s) === "working");
    expect(refused(release())).toEqual([409, "not_safe_to_free"]);
    playTo((s) => holder(s) === "completed");
    expect(release().status).toBe(200);
    expect(plain.state().grants.some((g) => g.resource === "mule_deck")).toBe(false);
    expect(plain.log().at(-1)).toMatchObject({ event: "released", operator_name: "Sam" });
  });

  it("frees a right nobody holds without a word", () => {
    runToState("awaiting_approval");
    const before = mission.log().length;
    expect(act("leases/mule_deck/release").status).toBe(200);
    expect(mission.log()).toHaveLength(before);
  });

  it("gives the two newest kept pictures, and a new name for each live view", () => {
    let views = 0;
    const view = (live, request_id = `view-${(views += 1)}`) => {
      const body = { schema: "hive.view_request/v1", request_id, operator_name: "Sam", target: "box_17", live, ...(live && { seconds: 30 }) };
      return send("POST", "/api/exec/views", checkPage(body));
    };
    expect(refused(view(false))).toEqual([409, "robot_not_ready"]);
    person();
    while (mission.state().state !== "ended" && !(view(false).body.pictures?.length >= 2)) person();
    const { pictures } = view(false).body;
    expect(pictures).toHaveLength(2);
    expect(pictures.every(mission.hasPicture)).toBe(true);
    expect(mission.hasPicture("none")).toBe(false);
    const { feed } = view(true, "view-twice").body;
    expect(view(true, "view-twice").body.feed).toBe(feed); // a double click
    expect(view(true).body.feed).not.toBe(feed);
  });
});

it("says in words that it cannot plan again and has no open question", () => {
  runToState("executing");
  expect(refused(send("POST", "/api/exec/mission/messages", { words: "Take the other box." }))).toEqual([409, "planner_down"]);
  expect(refused(send("POST", "/api/exec/mission/questions/q1", { choice: "a" }))).toEqual([409, "wrong_state"]);
  expect(mission.handle({ method: "GET", path: "/api/fleet" })).toBeNull();
});
