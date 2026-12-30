// @vitest-environment jsdom
// Tests the requests to the Executive: path, body against the shared page, and that the answer reaches every window.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { example, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { startClient } from "./client.js";
import * as exec from "./exec.js";
import { setName } from "./session.js";
import { getStore } from "./store.js";

const TASK = "m12.r3.t5";
const ATTEMPT = "m12.r3.t5.a1";

let calls;
let answer;
let port;
let client;

beforeEach(() => {
  calls = [];
  answer = missionStateAt(33);
  vi.stubGlobal("fetch", async (path, init) => {
    calls.push({ path, method: init.method, body: init.body && JSON.parse(init.body) });
    return { status: 200, ok: true, text: async () => JSON.stringify(answer) };
  });
  port = { sent: [], postMessage: (message) => port.sent.push(message) };
  client = startClient(port);
  setName("Sam");
});

afterEach(() => {
  client.close();
  vi.unstubAllGlobals();
});

const { plan_version, digest, allow } = example("executive", "approval--approve");
const plan = { plan_version, digest };

const act = { schema: "hive.operator_act/v1", act_id: expect.stringMatching(/^act-[0-9a-f]{8}$/), operator_name: "Sam" };
const approval = { schema: "hive.approval/v1", plan_version, digest, operator_name: "Sam" };

const cases = [
  [
    "startMission",
    () => exec.startMission("Bring the red box home"),
    "/api/exec/missions",
    {
      schema: "hive.mission_request/v1",
      request_id: expect.stringMatching(/^req-[0-9a-f]{8}$/),
      words: "Bring the red box home",
      operator_name: "Sam",
    },
  ],
  [
    "answerQuestion",
    () => exec.answerQuestion(example("executive", "question--which-box"), "The red one"),
    "/api/exec/mission/clarify",
    {
      schema: "hive.question_answer/v1",
      question_id: example("executive", "question--which-box").question_id,
      words: "The red one",
      operator_name: "Sam",
    },
  ],
  [
    "sendMessage",
    () => exec.sendMessage("Look behind the door", "next_stage"),
    "/api/exec/mission/messages",
    {
      schema: "hive.operator_message/v1",
      message_id: expect.stringMatching(/^msg-[0-9a-f]{8}$/),
      words: "Look behind the door",
      when: "next_stage",
      operator_name: "Sam",
    },
  ],
  [
    "approvePlan",
    () => exec.approvePlan(plan, { allow, watcherName: "Kim" }),
    "/api/exec/mission/approval",
    { ...approval, decision: "approve", allow, watcher_name: "Kim" },
  ],
  ["editPlan", () => exec.editPlan(plan, "Use the mule first"), "/api/exec/mission/approval", { ...approval, decision: "edit", words: "Use the mule first" }],
  ["rejectPlan with words", () => exec.rejectPlan(plan, "Too long"), "/api/exec/mission/approval", { ...approval, decision: "reject", words: "Too long" }],
  ["rejectPlan without words", () => exec.rejectPlan(plan, ""), "/api/exec/mission/approval", { ...approval, decision: "reject" }],
  ["suspendMission", () => exec.suspendMission("Someone walks in"), "/api/exec/mission/suspend", { ...act, words: "Someone walks in" }],
  ["resumeMission", () => exec.resumeMission(), "/api/exec/mission/resume", act],
  ["endMission", () => exec.endMission(), "/api/exec/mission/end", act],
  ["stepDone", () => exec.stepDone(TASK), `/api/exec/mission/steps/${TASK}/done`, act],
  ["stepCannot", () => exec.stepCannot(TASK, "No battery left"), `/api/exec/mission/steps/${TASK}/cannot`, { ...act, words: "No battery left" }],
  ["releaseDeck", () => exec.releaseDeck(), "/api/exec/leases/mule_deck/release", act],
  ["releaseMotion", () => exec.releaseMotion(), "/api/exec/leases/motion/release", act],
];

describe("the buttons of the mission", () => {
  it.each(cases)("%s sends its page", async (_name, send, path, body) => {
    await expect(send()).resolves.toEqual(answer);
    expect(calls).toHaveLength(1);
    expect(calls[0]).toMatchObject({ path, method: "POST" });
    expect(calls[0].body).toEqual(body);
    checkPage(calls[0].body);
  });

  it("shares the answer with this window and with the worker", async () => {
    await exec.resumeMission();
    expect(getStore().mission).toEqual(answer);
    expect(port.sent.at(-1)).toEqual({ type: "mission", state: answer });
  });

  it("waits for the name before anything is sent", async () => {
    sessionStorage.clear();
    const sending = exec.suspendMission();
    await Promise.resolve();
    expect(calls).toHaveLength(0);
    setName("Kim");
    await sending;
    expect(calls[0].body.operator_name).toBe("Kim");
  });

  it("does not send a cannot without a reason", async () => {
    await expect(exec.stepCannot(TASK, "  ")).rejects.toThrow(TypeError);
    expect(calls).toHaveLength(0);
  });

  it("does not send an approval without the name of the person at the physical stop", async () => {
    await expect(exec.approvePlan(plan, { allow, watcherName: " " })).rejects.toThrow(TypeError);
    await expect(exec.approvePlan(plan, { allow })).rejects.toThrow(TypeError);
    expect(calls).toHaveLength(0);
  });

  it("passes a refusal on and leaves the mission as it is", async () => {
    vi.stubGlobal("fetch", async () => ({
      status: 409,
      ok: false,
      text: async () => JSON.stringify(example("executive", "exec_refusal--plan-changed")),
    }));
    await expect(exec.approvePlan(missionPlan(), { allow: [], watcherName: "Kim" })).rejects.toMatchObject({ kind: "refused", status: 409 });
    expect(getStore().mission).toBeNull();
  });
});

describe("answerHandUp", () => {
  it("allows extra tries", async () => {
    await exec.answerHandUp(ATTEMPT, { kind: "retry", extraTries: 1 });
    const { body, path } = calls[0];
    expect(path).toBe(`/api/exec/mission/hand-ups/${ATTEMPT}/answer`);
    expect(body).toMatchObject({ attempt_id: ATTEMPT, kind: "retry", extra_tries: 1, answered_by: "lead", operator_name: "Sam" });
    expect(body).not.toHaveProperty("words");
    checkPage(body);
  });

  it("sends words", async () => {
    await exec.answerHandUp(ATTEMPT, { kind: "clarify", words: "Take the left one" });
    expect(calls[0].body.words).toBe("Take the left one");
    expect(calls[0].body).not.toHaveProperty("extra_tries");
    checkPage(calls[0].body);
  });
});

describe("askView", () => {
  it("asks for kept pictures of any robot and does not touch the mission", async () => {
    answer = { pictures: ["p204"] };
    await expect(exec.askView({ target: "box_17", live: false, seconds: 60, maxAgeS: 30 })).resolves.toEqual(answer);
    expect(calls[0].path).toBe("/api/exec/views");
    expect(calls[0].body).toMatchObject({ target: "box_17", live: false, max_age_s: 30 });
    expect(calls[0].body).not.toHaveProperty("seconds");
    expect(calls[0].body).not.toHaveProperty("robot_id");
    checkPage(calls[0].body);
    expect(getStore().mission).toBeNull();
  });

  it("asks one robot for a live feed", async () => {
    await exec.askView({ target: "box_17", robotId: "drone-01", cameraKind: "color", live: true, seconds: 60, maxAgeS: 30 });
    expect(calls[0].body).toMatchObject({ robot_id: "drone-01", camera_kind: "color", live: true, seconds: 60 });
    expect(calls[0].body).not.toHaveProperty("max_age_s");
    checkPage(calls[0].body);
  });
});

it("makes the addresses of pictures and of the export", () => {
  expect(exec.pictureUrl("m12", "p204")).toBe("/api/exec/missions/m12/frames/p204");
  expect(exec.exportUrl("m12")).toBe("/api/exec/missions/m12/export");
});
