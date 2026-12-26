// Tests the items of the thread and the reason why the goal box is closed.
import { describe, expect, it } from "vitest";
import { caseLines, logEvents, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { goalBlock, newestPlan, planningSince, takesMessages, threadItems } from "./threadModel.js";

const caseLog = (id) =>
  caseLines(id)
    .filter((line) => line.schema === "hive.log_event/v1")
    .map((line) => line.body);
const row = (seq, event, more = {}) => ({ seq, at: 100 + seq, event, words: `words of ${event}`, ...more });
const types = (items) => items.map((item) => item.type);

describe("threadItems", () => {
  it("starts the shared mission with the words of the goal and puts the plan at the time it was made", () => {
    const mission = { ...missionStateAt(33), plan: missionPlan() };
    const items = threadItems({ mission, log: logEvents(), plans: [] });
    expect(items[0]).toMatchObject({ type: "goal", words: mission.plan.words });
    const plan = items.findIndex((item) => item.type === "plan");
    expect(items[plan].plan.plan_version).toBe(1);
    for (const item of items.slice(0, plan)) expect(item.at).toBeLessThanOrEqual(mission.plan.made_at);
    expect(new Set(items.map((item) => item.key)).size).toBe(items.length);
  });

  it("orders by seq and leaves out the rows that belong elsewhere", () => {
    const log = [row(3, "ended"), row(1, "mission_created", { operator_name: "Sam" }), row(2, "task_sent")];
    const items = threadItems({ mission: null, log, plans: [] });
    expect(types(items)).toEqual(["goal", "note"]);
    expect(items[0].name).toBe("Sam");
  });

  it("joins a question and its answer and leaves the open question to its card", () => {
    const ask = (seq, id) => row(seq, "question_asked", { message: { question_id: id, words: `Question ${id}` } });
    const log = [
      ask(1, "q1"),
      row(2, "question_answered", { operator_name: "Sam", message: { question_id: "q1", words: "The red one" } }),
      ask(3, "q2"),
    ];
    const items = threadItems({ mission: { question: { question_id: "q2" } }, log, plans: [] });
    expect(items).toHaveLength(1);
    expect(items[0]).toMatchObject({ type: "question", words: "Question q1", answer: "The red one", name: "Sam" });
  });

  it("says who decided", () => {
    const words = (event) => threadItems({ mission: null, log: [event] })[0].words;
    expect(words(row(1, "plan_approved", { operator_name: "Sam", message: { decision: "approve" } }))).toBe("Approved by Sam.");
    expect(words(row(1, "plan_approved", { message: { decision: "approve", operator_name: "envelope" } }))).toBe(
      "Applied inside your approval.",
    );
    expect(words(row(1, "plan_approved", { operator_name: "Sam", message: { decision: "reject" } }))).toBe("words of plan_approved");
  });

  it("shows a repair once, with the plan before it and the reason", () => {
    const log = caseLog("grip-fails");
    const next = log.find((event) => event.event === "plan_proposed").message;
    const items = threadItems({ mission: { plan: next }, log, plans: [missionPlan(), next] });
    const cards = items.filter((item) => item.type === "plan");
    expect(cards.map((item) => item.plan.plan_version)).toEqual([1, 2]);
    expect(cards[0]).toMatchObject({ previous: null, reason: null });
    expect(cards[1].previous.plan_version).toBe(1);
    expect(cards[1].reason).toBeTruthy();
    expect(types(items)).toContain("notice");
    expect(types(items).slice(types(items).lastIndexOf("plan"))).toContain("approved");
  });

  it("shows the open question only in its own card, and later as a line when nothing had failed", () => {
    const asked = row(3, "recovery", { words: "Plan version 2 is dropped, and the work waits." });
    const failed = row(4, "recovery", { reason: "PROOF_FAILED", class: "unknown_outcome" });
    expect(types(threadItems({ mission: { ask: { words: asked.words } }, log: [asked, failed] }))).toEqual(["notice"]);
    expect(types(threadItems({ mission: { ask: { words: failed.words } }, log: [asked, failed] }))).toEqual(["note"]);
    expect(threadItems({ mission: {}, log: [asked] })[0]).toMatchObject({ type: "note", words: asked.words });
  });

  it("takes the words of an edit as the reason, and knows that rejecting then still ends the mission", () => {
    const first = missionPlan();
    const second = { ...missionPlan(), plan_version: 2, digest: "sha256:2" };
    const log = [
      row(1, "plan_proposed", { message: first }),
      row(2, "plan_approved", { operator_name: "Sam", message: { decision: "edit", words: "Use the mule" } }),
      row(3, "plan_proposed", { message: second }),
    ];
    const cards = threadItems({ mission: null, log, plans: [] }).filter((item) => item.type === "plan");
    expect(cards.map((item) => [item.reason, item.ends])).toEqual([
      [null, true],
      ["Use the mule", true],
    ]);
  });

  it("does not end the mission by a rejection once a plan was approved", () => {
    const log = [
      row(1, "plan_proposed", { message: missionPlan() }),
      row(2, "plan_approved", { operator_name: "Sam", message: { decision: "approve" } }),
      row(3, "plan_proposed", { message: { ...missionPlan(), plan_version: 2 } }),
    ];
    const cards = threadItems({ mission: null, log, plans: [] }).filter((item) => item.type === "plan");
    expect(cards.map((item) => item.ends)).toEqual([true, false]);
  });

  it("does not claim that a rejection ends the mission when the first rows of the log are gone", () => {
    const log = [row(400, "plan_proposed", { message: { ...missionPlan(), plan_version: 5 } })];
    expect(threadItems({ mission: null, log, plans: [] })[0].ends).toBe(false);
  });
});

describe("the state of the mission", () => {
  const conn = { up: true };

  it.each([
    [null, "Reading the mission state ..."],
    [{ mission_id: "m12", state: "planning" }, "Hive is planning."],
    [{ mission_id: "m12", state: "clarifying" }, "Answer the question above."],
    [{ mission_id: "m12", state: "awaiting_approval" }, "Approve, change or reject the plan above."],
    [{ mission_id: "m12", state: "ending" }, "The mission is ending."],
  ])("closes the goal box for %j", (mission, reason) => {
    expect(goalBlock({ mission, conn })).toEqual({ reason });
  });

  it("opens the goal box before a mission, after it, and while it runs", () => {
    expect(goalBlock({ mission: missionStateAt(1), conn })).toBeNull();
    expect(goalBlock({ mission: missionStateAt(333), conn })).toBeNull();
    for (const state of ["executing", "recovering", "fresh_look", "suspended"]) {
      expect(goalBlock({ mission: { mission_id: "m12", state }, conn })).toBeNull();
      expect(takesMessages({ mission_id: "m12", state })).toBe(true);
    }
    expect(takesMessages(missionStateAt(333))).toBe(false);
  });

  it("says that the Executive is down before anything else", () => {
    expect(goalBlock({ mission: null, conn: { up: false } }).reason).toMatch(/^The Executive does not answer\./);
  });

  it("closes the box for a state it does not know", () => {
    expect(goalBlock({ mission: { mission_id: "m12", state: "dancing" }, conn }).reason).toBeTruthy();
  });

  it("knows the newest plan and when the planning began", () => {
    const second = { ...missionPlan(), plan_version: 2 };
    expect(newestPlan({ mission: { plan: missionPlan() }, plans: [second] })).toBe(second);
    expect(newestPlan({ mission: null, plans: [] })).toBeNull();
    expect(planningSince([row(1, "mission_created"), row(2, "question_answered"), row(3, "arena_checked")])).toBe(102);
    expect(planningSince([])).toBeNull();
  });

  it("counts the planning from the end of the task that a message had to wait for", () => {
    const wait = [row(1, "plan_approved"), row(2, "operator_message"), row(300, "agent_event"), row(400, "proof")];
    expect(planningSince(wait)).toBe(500);
    expect(planningSince([...wait, row(401, "stop_seen")])).toBe(500);
    expect(planningSince([row(1, "agent_event"), row(2, "operator_message")])).toBe(102);
  });
});
