// The reader of the shared mission: 14 scripts, the answers to a person, and the small readers.
import { describe, expect, it } from "vitest";
import { missionPlan } from "../src/testing/fixtures.js";
import { checkPage } from "./pages.mjs";
import * as script from "./script.mjs";

const { answerTo, canonical, createNames, httpOf, listCases, loadScript, newTasks, pageAt, picturesIn, readPackages, sha256, spareTasks } = script;
const { robotsBeforeResume } = script;
const ids = listCases().map(({ id }) => id);

describe("loadScript", () => {
  it("knows the 13 cases", () => expect(ids).toHaveLength(13));

  it.each([null, ...ids])("gives lines in the order of time, with an answer for each person: %s", (caseId) => {
    const { lines, epoch, ends } = loadScript({ caseId });
    expect(epoch).toBe(1798113600);
    expect(ends).not.toBe("");
    expect(lines.map((line) => line.n)).toEqual(lines.map((_, i) => i + 1));
    expect(lines.every((line, i) => i === 0 || line.t >= lines[i - 1].t)).toBe(true);
    lines.forEach((line, i) => {
      if (!line.person) return;
      const answer = lines[answerTo(lines, i)];
      expect(answer, line.carrier).toMatchObject({ carrier: line.carrier });
      expect(answer.person).toBe(false);
    });
  });

  it("puts the lines of a case behind the line where it branches off", () => {
    const { title, lines } = loadScript({ caseId: "stop-all" });
    expect(title).toBe("STOP ALL while the mule docks");
    expect(lines.slice(213, 217).map((line) => line.carrier)).toEqual([
      "/hive/mule_01/cmd_vel_agent",
      "POST /api/gw/mule-01/stop",
      "POST /api/gw/rover-01/stop",
      "POST /api/gw/drone-01/stop",
    ]);
  });

  it("says which cases there are when the name is wrong", () => {
    expect(() => loadScript({ caseId: "no-such" })).toThrow(`There is no case "no-such". The cases are: ${ids.join(", ")}.`);
  });

  it("counts only a request of the app that changes something as the work of a person", () => {
    const people = loadScript().lines.filter((line) => line.person);
    expect(people.map((line) => line.n)).toEqual([18, 32, 34, 36, 76, 157, 159, 167, 169, 285]);
  });
});

it("reads the address out of a carrier, and nothing out of a topic", () => {
  expect(httpOf("POST /api/exec/missions")).toEqual({ method: "POST", path: "/api/exec/missions" });
  expect(httpOf("/hive/world/changes")).toBeNull();
  expect(httpOf(undefined)).toBeNull();
});

describe("the task list of a plan", () => {
  it("starts with waiting tasks, and keeps the finished work of the plan before", () => {
    const plan = missionPlan();
    const first = newTasks(plan);
    expect(first).toHaveLength(plan.tasks.length);
    expect(new Set(first.map((task) => task.state))).toEqual(new Set(["waiting"]));
    const before = [{ task_id: "t1", state: "done", attempt_id: "a1" }, { task_id: "t2", state: "failed" }, { task_id: "t90", state: "failed" }];
    const second = newTasks({ tasks: [{ task_id: "t1" }, { task_id: "t2" }] }, before);
    expect(second).toEqual([before[2], { task_id: "t1", state: "waiting" }, { task_id: "t2", state: "waiting" }]);
  });

  it("finds the spare tasks behind a task, and the spares of those", () => {
    const plan = { tasks: [{ task_id: "a" }, { task_id: "b", only_if_unproven: "a" }, { task_id: "c", only_if_unproven: "b" }, { task_id: "d" }] };
    expect(spareTasks(plan, "a", newTasks(plan))).toEqual(["b", "c"]);
    expect(spareTasks(plan, "d", newTasks(plan))).toEqual([]);
  });
});

describe("the robots that Resume needs, by the rule of the Executive", () => {
  const plan = missionPlan();
  const doneUpTo = (n) => plan.tasks.map(({ task_id }) => ({ task_id, state: Number(task_id.slice(1)) <= n ? "done" : "interrupted" }));

  it("asks for a robot whose own task comes first, and not for one that a person places or gives a battery first", () => {
    expect(robotsBeforeResume(plan, doneUpTo(3))).toEqual(["drone-01", "rover-01"]);
    expect(robotsBeforeResume(plan, doneUpTo(8))).toEqual(["rover-01"]);
    expect(robotsBeforeResume(plan, doneUpTo(10))).toEqual(["rover-01", "mule-01", "drone-01"]);
  });

  it("asks for no robot whose work is over, and for none without a plan", () => {
    expect(robotsBeforeResume(plan, doneUpTo(16))).toEqual(["drone-01"]);
    expect(robotsBeforeResume(plan, doneUpTo(19))).toEqual([]);
    expect(robotsBeforeResume(undefined, undefined)).toEqual([]);
  });

  it("counts a task without a line as coming", () => {
    expect(robotsBeforeResume(plan, [])).toEqual(["rover-01", "drone-01"]);
  });
});

it("finds the observations with a kept picture anywhere in a message", () => {
  const seen = { observation_id: "o1", has_picture: true };
  expect(picturesIn({ a: [seen, { observation_id: "o2", has_picture: false }], b: { c: { observation_id: "o3", has_picture: true } } })).toEqual(["o1", "o3"]);
});

it("puts the person who uses the app in the place of the scripted one, but leaves a plan as it is", () => {
  const names = createNames();
  names.learn({ operator_name: "Sam" }, { operator_name: "Bo" });
  expect(names.put({ by: "Sam", words: "Sam and Kim. Same day.", state: "Sam" })).toEqual({ by: "Bo", words: "Bo and Kim. Same day.", state: "Sam" });
  const plan = { schema: "hive.plan/v1", words: "Sam looks." };
  expect(names.put({ message: plan }).message).toBe(plan);
});

it("computes the digest that the shared plan carries", () => {
  const { digest, ...plan } = missionPlan();
  expect(sha256(canonical(plan))).toBe(`sha256:${digest}`);
});

it("gives packages that fit their page, with every button passed", () => {
  const packages = readPackages();
  expect(Object.keys(packages)).toEqual(["rover-01", "mule-01", "drone-01"]);
  for (const pkg of Object.values(packages)) {
    checkPage(pkg);
    expect(pkg.remote_control.controls.length).toBeGreaterThan(0);
    expect(pkg.remote_control.controls.every((control) => control.passed)).toBe(true);
  }
});

it.each([
  ["POST /api/exec/missions", "hive.mission_request/v1"],
  ["POST /api/exec/views", "hive.view_request/v1"],
  ["POST /api/exec/mission/approval", "hive.approval/v1"],
  ["POST /api/exec/mission/suspend", "hive.operator_act/v1"],
  ["POST /api/exec/mission/steps/t1/done", "hive.operator_act/v1"],
  ["POST /api/exec/leases/mule_deck/release", "hive.operator_act/v1"],
  ["PUT /api/exec/llm/slots/decide", "hive.model_slot/v1"],
  ["POST /api/gw/rover-01/stop", "hive.stop_request/v1"],
  ["POST /api/gw/rover-01/rearm", "hive.rearm_request/v1"],
  ["GET /api/exec/state", undefined],
])("knows which page belongs to %s", (carrier, page) => expect(pageAt(carrier)).toBe(page));
