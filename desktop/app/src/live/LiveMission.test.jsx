// @vitest-environment jsdom
// The whole screen of a running mission, on the states of the shared mission and of its cases.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { caseLines, fleetStatus, logEvents, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { LiveMission } from "./LiveMission.jsx";

vi.mock("../mission/planText.js", () => ({ checkWords: (check) => `Check ${check.pred}` }));

const plan = missionPlan();
const fleet = fleetStatus();
let posts;
beforeEach(() => {
  posts = [];
  setName("Sam");
  vi.stubGlobal("fetch", async (path, init) => {
    posts.push({ path, body: JSON.parse(init.body) });
    return new Response(JSON.stringify(missionStateAt(77)), { status: 200 });
  });
});
afterEach(() => vi.unstubAllGlobals());

/* The shared log leaves out the row of the approval. */
const approval = (version, decision = "approve") => ({ mission_id: plan.mission_id, seq: 2, at: 1, event: "plan_approved", operator_name: "Sam", message: { plan_version: version, decision } });
const approvedLog = () => [approval(1), ...logEvents()];
const show = (mission, more = {}) =>
  render(<LiveMission fleet={fleet} log={approvedLog()} mission={mission} now={fleet.sent_at + 1} plans={[plan]} {...more} />);
const button = (name) => screen.queryByRole("button", { name });
const click = (name) => act(async () => fireEvent.click(button(name)));
const stage = (words) => screen.getByRole("button", { name: new RegExp(`^${words}`) });
const stateOf = (n, change) => ({ ...missionStateAt(n), ...change });

describe("the shared mission", () => {
  it("opens the stage that runs and leaves the others closed", () => {
    show(missionStateAt(77));
    expect([1, 2, 3, 4].map((n) => stage(`${n}\\.`).getAttribute("aria-expanded"))).toEqual(["false", "true", "false", "false"]);
    expect(screen.getByTestId("task-t2").dataset.state).toBe("running");
    expect(screen.queryByTestId("task-t1")).toBeNull();
    fireEvent.click(stage("1\\."));
    expect(screen.getByTestId("task-t1").dataset.state).toBe("done");
  });

  it("says after the approval which robots a person must re-arm before anything moves", () => {
    const { rerender } = show(missionStateAt(33));
    const list = () => screen.queryByRole("list", { name: "Robots that are not ready" });
    expect(screen.getByText("Robots are still stopped")).toBeTruthy();
    expect(within(list()).getAllByRole("listitem").map((row) => row.textContent.slice(0, 8))).toEqual(["rover-01", "drone-01"]);
    expect(within(list()).getAllByRole("link")[0].getAttribute("href")).toBe("#/fleet/rover-01");

    const free = { ...fleet, robots: fleet.robots.map((robot) => ({ ...robot, stop: { ...robot.stop, value: "none" }, mode: { ...robot.mode, value: "agent" } })) };
    rerender(<LiveMission fleet={free} log={approvedLog()} mission={missionStateAt(33)} now={fleet.sent_at + 1} plans={[plan]} />);
    expect(list()).toBeNull();
  });

  it("asks nobody to re-arm a robot while a person is on the floor", () => {
    show(missionStateAt(77));
    expect(screen.queryByText(/still stopped/)).toBeNull();
  });

  it("asks the person for the step that runs", async () => {
    show(missionStateAt(77));
    await click("Done");
    expect(posts[0].path).toBe("/api/exec/mission/steps/t2/done");
  });

  it("calls the robot of a step stopped only by a fresh fleet status", () => {
    const props = { fleet, log: approvedLog(), mission: missionStateAt(158), plans: [plan] };
    const { rerender } = render(<LiveMission {...props} now={fleet.sent_at + 1} />);
    expect(screen.getAllByText(/^The robot is stopped now/).length).toBeGreaterThan(0);
    rerender(<LiveMission {...props} now={fleet.sent_at + 60} />);
    expect(screen.queryByText(/^The robot is stopped now/)).toBeNull();
  });

  it("still says that the step was done when the tab is opened again", () => {
    const mission = missionStateAt(77);
    const row = { mission_id: mission.mission_id, seq: 999, at: fleet.sent_at, event: "person_step", task_id: "t2", operator_name: "Sam", words: "Done." };
    show(mission, { log: [...approvedLog(), row] });
    expect(screen.getByText(/^Done at .* Hive checks it now\.$/)).toBeTruthy();
  });

  it("closes a stage that is over and opens the next one when the state moves on", () => {
    const { rerender } = show(missionStateAt(77));
    rerender(<LiveMission fleet={fleet} log={approvedLog()} mission={missionStateAt(158)} now={fleet.sent_at} plans={[plan]} />);
    expect([2, 3].map((n) => stage(`${n}\\.`).getAttribute("aria-expanded"))).toEqual(["false", "true"]);
  });

  it("shows the proof from the log, and its evidence behind Why", async () => {
    show(missionStateAt(158));
    fireEvent.click(stage("2\\."));
    const row = within(screen.getByTestId("task-t4"));
    expect(row.getByTestId("proof").dataset.verdict).toBeTruthy();
    await act(async () => fireEvent.click(row.getByRole("button", { name: "Why?" })));
    expect(screen.getByRole("dialog").textContent).toContain("m12 T4: ");
    await click("Close");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("ends with the end card and no buttons that change the mission", () => {
    show(missionStateAt(333));
    expect(screen.getByText("The mission is over")).toBeTruthy();
    for (const name of ["Hold and ask me", "End the mission", "Done", "Resume"]) expect(button(name)).toBeNull();
    expect(stage("4\\.").getAttribute("aria-expanded")).toBe("false");
  });

  it("works for the end state when no plan is known at all", () => {
    const { plan: _, ...bare } = missionStateAt(333);
    show(bare, { plans: [] });
    expect(screen.getByText("The mission is over")).toBeTruthy();
    expect(screen.getAllByTestId(/^task-/)).toHaveLength(bare.tasks.length);
  });
});

it("keeps the words of a task that only an earlier plan has", () => {
  const next = { ...plan, plan_version: plan.plan_version + 1, tasks: plan.tasks.slice(1) };
  show(stateOf(77, { plan: next }), { plans: [plan, next] });
  fireEvent.click(stage("Tasks of an earlier plan"));
  expect(within(screen.getByTestId("task-t1")).getByText(plan.tasks[0].words)).toBeTruthy();
});

describe("what a person can do while it runs", () => {
  it("holds the mission, or ends it after one more question", async () => {
    show(missionStateAt(286));
    await click("Hold and ask me");
    expect(posts[0]).toMatchObject({ path: "/api/exec/mission/suspend", body: { words: "Hold and ask me" } });
    await click("End the mission");
    await click("Yes, end it");
    expect(posts.at(-1).path).toBe("/api/exec/mission/end");
  });

  it("closes them while the Executive is down", () => {
    show(missionStateAt(286), { disabled: true });
    expect(button("Hold and ask me").disabled).toBe(true);
    expect(button("End the mission").disabled).toBe(true);
    expect(button("Done").disabled).toBe(true);
  });
});

describe("a plan that nobody approved", () => {
  const tasks = plan.tasks.map(({ task_id }) => ({ task_id, state: task_id === "t16" ? "interrupted" : "done" })); // only the mule has work left
  const second = { ...plan, plan_version: 2, tasks: plan.tasks.filter((task) => task.robot_id === "rover-01") };
  const suspended = { mission_id: plan.mission_id, state: "suspended", suspend_cause: "executive_restart", last_event: 9 };
  const proposed = (made) => ({ mission_id: plan.mission_id, seq: made.plan_version, at: 1, event: "plan_proposed", message: made });
  const notReady = () => screen.queryByRole("list", { name: "Robots that are not ready" })?.textContent ?? "";

  // The app keeps the plan of the state before when an answer leaves it out, so the proposal can come with the state too.
  it.each([["from the log", {}], ["kept with the state", { plan }]])("needs no robot at Resume: %s", (_, kept) => {
    show({ ...suspended, ...kept }, { log: [proposed(plan)] });
    expect(notReady()).toBe("");
    expect(button("Resume").disabled).toBe(false);
  });

  it.each([["from the log", {}], ["kept with the state", { plan: second }]])("leaves the approved plan in force: %s", (_, kept) => {
    const log = [proposed(plan), approval(1), proposed(second), approval(2, "reject")];
    show({ ...suspended, ...kept, tasks }, { log, plans: [plan, second] });
    expect(notReady()).toContain("mule-01");
    expect(notReady()).not.toContain("rover-01");
    expect(button("Resume").disabled).toBe(true);
  });

  it.each(["suspended", "fresh_look", "ending", "ended"])("is not shown as the plan of the mission in the state %s", (state) => {
    const waiting = plan.tasks.map(({ task_id }) => ({ task_id, state: "waiting" }));
    show({ ...suspended, state, plan, tasks: waiting }, { log: [proposed(plan), approval(1, "reject")] });
    expect(screen.queryByRole("button", { name: /^Tasks/ })).toBeNull();
    expect(screen.queryByRole("button", { name: /^1\. / })).toBeNull();
    expect(screen.queryByText(/The plan is not reported yet/)).toBeNull();
  });

  it("is shown at once when the mission executes: the approval can come to the log after the state", () => {
    show(stateOf(33, { plan }), { log: [proposed(plan)] });
    expect(stage("1\\. ")).toBeTruthy();
  });
});

describe("the other states", () => {
  it.each([
    ["fresh_look", "Looking again before going on."],
    ["ending", "The end checklist runs."],
  ])("%s has one plain line", (state, words) => {
    show(stateOf(77, { state }));
    expect(screen.getAllByRole("status")[0].textContent).toBe(words);
  });

  describe("a mission that ends while the drone flies", () => {
    const ENDS = { mission_id: missionStateAt(77).mission_id, seq: 999, at: 1, event: "ending", operator_name: "Sam", robot_id: "drone-01" };
    const headline = (row, landing) => {
      const tasks = missionStateAt(77).tasks.map((line) => (line.task_id === "t8" ? { ...line, state: landing } : line));
      show(stateOf(77, { state: "ending", tasks }), { log: [row] });
      return screen.getAllByRole("status")[0].textContent;
    };

    it.each([
      ["waiting", true], ["running", true], ["failed", true], ["done", false],
    ])("says that the drone lands first while its landing is %s", (landing, waits) => {
      const words = "Sam ends the mission. The drone lands first, then the checklist runs.";
      expect(headline({ ...ENDS, task_id: "t8", words }, landing)).toBe(waits ? words : "The end checklist runs.");
    });

    it("says it too when the drone lands by itself", () => {
      const words = "Sam ends the mission. The drone lands by itself, then the checklist runs.";
      expect(headline({ ...ENDS, words }, "skipped")).toBe(words);
    });
  });

  it("has a line for a repair that code makes, from the log", () => {
    const row = { mission_id: missionStateAt(77).mission_id, seq: 999, at: 1, event: "recovery", words: "The box moved. The drone looks again." };
    show(stateOf(77, { state: "recovering" }), { log: [row] });
    expect(screen.getByText("The box moved. The drone looks again.")).toBeTruthy();
  });

  it("shows the question of the Executive with one End button", () => {
    const ask = { reason: "PROOF_FAILED", class: "unknown_outcome", words: "Is the box on the deck?" };
    show(stateOf(286, { state: "recovering", ask }));
    expect(screen.getByText("Is the box on the deck?")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "End the mission" })).toHaveLength(1);
    expect(button("Hold and ask me")).toBeNull();
  });

  it("shows a question of a robot with the time since its last event", () => {
    const mission = missionStateAt(168);
    const attempt_id = "m12.r1.t12.a1";
    const row = { mission_id: mission.mission_id, seq: 999, at: fleet.sent_at - 29, event: "agent_event", attempt_id, words: "asks" };
    const hand_up = { kind: "unsure", words: "Two boxes fit.", tried: [], irreversible_next: false };
    show({ ...mission, hand_ups: [{ attempt_id, robot_id: "rover-01", hand_up }] }, { log: [row] });
    expect(screen.getByText("rover-01 asks")).toBeTruthy();
    expect(screen.getByText("It has waited for 30 s.")).toBeTruthy();
  });

  it("shows the loading of the mule while it goes on, and not after it", () => {
    const tasks = missionStateAt(286).tasks.map((line) => (line.task_id === "t15" ? { ...line, state: "running" } : line));
    const { unmount } = show(stateOf(286, { tasks }));
    expect(screen.getByText("Loading the mule")).toBeTruthy();
    unmount();
    show(missionStateAt(286));
    expect(screen.queryByText("Loading the mule")).toBeNull();
  });

  it("lets a person free the right to move when nobody can give it back", () => {
    const grants = [{ grant_id: "g1", resource: "motion", robot_id: "mule-01", holder: "x" }];
    show(stateOf(286, { state: "suspended", suspend_cause: "link_lost", grants }));
    expect(button("Release the right to move")).toBeTruthy();
    expect(screen.queryByText("Loading the mule")).toBeNull();
  });

  it("does not show the loading of the mule when a stop interrupted it before it began", () => {
    const tasks = plan.tasks.map(({ task_id }) => ({ task_id, state: ["t1", "t2", "t3"].includes(task_id) ? "done" : "interrupted" }));
    const grants = [{ grant_id: "g1", resource: "motion", robot_id: "drone-01", holder: "m12.r1.t4.a1" }];
    show(stateOf(77, { state: "suspended", suspend_cause: "stop_all", tasks, grants }));
    expect(screen.queryByText("Loading the mule")).toBeNull();
    expect(screen.getByText("Rights that are still held")).toBeTruthy();
    expect(screen.getByText("drone-01 still holds the right to move.")).toBeTruthy();
    expect(screen.queryByText(/^T13 /)).toBeNull();
    expect(screen.queryByText("Nobody holds the deck.")).toBeNull();
  });

  it("shows the loading of the mule when a stop interrupted it after it began, or while somebody holds the deck", () => {
    const interrupted = plan.tasks.map(({ task_id }) => ({ task_id, state: Number(task_id.slice(1)) < 13 ? "done" : "interrupted" }));
    const begun = interrupted.map((entry) => (entry.task_id === "t13" ? { ...entry, attempt_id: "m12.r1.t13.a1", attempt_state: "canceled" } : entry));
    const { unmount } = show(stateOf(286, { state: "suspended", suspend_cause: "stop_all", tasks: begun }));
    expect(screen.getByText("Loading the mule")).toBeTruthy();
    unmount();
    const deck = [{ grant_id: "g2", resource: "mule_deck", robot_id: "rover-01", holder: "m12.r1.t15.a1" }];
    show(stateOf(286, { state: "suspended", suspend_cause: "stop_all", tasks: interrupted, grants: deck }));
    expect(screen.getByText("Loading the mule")).toBeTruthy();
    expect(screen.getByText(/rover-01 holds the deck\./)).toBeTruthy();
  });

  it("says that the tasks come later when neither plan nor tasks are reported", () => {
    show({ mission_id: "m12", state: "fresh_look", last_event: 1 }, { plans: [], log: undefined });
    expect(screen.getByText(/The tasks appear here when it comes/)).toBeTruthy();
  });
});

describe("the cases", () => {
  const ids = ["stop-all", "wifi-gap", "agent-restart", "executive-restart", "grip-fails", "two-boxes-fit", "pilot-takes-over"];
  const more = ["model-silent", "box-not-on-deck", "robot-changed", "nothing-red", "person-in-the-way", "battery-low"];
  const RUNS = new Set(["executing", "recovering", "suspended", "fresh_look", "ending", "ended"]);

  it.each([...ids, ...more])("%s: every state it goes through can be drawn", (id) => {
    const bodies = caseLines(id).map((line) => line.body).filter(Boolean);
    const log = bodies.filter((body) => body.event);
    for (const mission of bodies.filter((body) => RUNS.has(body.state) && "last_event" in body)) {
      const { container, unmount } = show(mission, { log: log.filter((event) => event.seq <= mission.last_event) });
      expect(container.textContent).not.toMatch(/undefined|NaN|\[object/);
      expect(Boolean(screen.queryByText("The mission is suspended"))).toBe(mission.state === "suspended");
      expect(Boolean(screen.queryByText("The Executive asks"))).toBe(Boolean(mission.ask));
      expect(Boolean(screen.queryByText("The mission is over"))).toBe(mission.state === "ended");
      unmount();
    }
  });
});
