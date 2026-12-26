// @vitest-environment jsdom
// Tests what the thread shows in each state of the mission. The cards of the running mission are stand-ins.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { logEvents, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { EXAMPLE_GOAL, Thread } from "./Thread.jsx";
import { threadItems } from "./threadModel.js";

const answers = vi.hoisted(() => []);
vi.mock("../api/exec.js", () => ({
  answerQuestion: async (question, words) => answers.push([question.question_id, words]),
  approvePlan: async () => {},
  editPlan: async () => {},
  rejectPlan: async () => {},
}));
vi.mock("../live/LiveMission.jsx", () => ({
  LiveMission: ({ mission, disabled }) => <p>{`Running card, ${mission.state}, ${disabled ? "off" : "on"}`}</p>,
}));
vi.mock("../live/RepairNotice.jsx", () => ({ RepairNotice: ({ event }) => <p>{`Repair: ${event.words}`}</p> }));
vi.mock("../live/ArenaCard.jsx", () => ({ ArenaCard: () => <p>Arena card</p> }));
vi.mock("../live/liveModel.js", async (original) => ({ ...(await original()), answeredBy: (event) => event.decided_by }));

const row = (seq, event, more = {}) => ({ seq, at: 1000 + seq, event, words: `words of ${event}`, ...more });
const up = { up: true, since: 0 };

function show({ mission, log = [], plans = [], ...rest }) {
  const items = threadItems({ mission, log, plans });
  return render(<Thread conn={up} fleet={null} items={items} log={log} mission={mission} now={1010} plans={plans} {...rest} />);
}

describe("Thread", () => {
  it("offers an example before the first mission", () => {
    const filled = [];
    show({ mission: missionStateAt(1), onExample: (words) => filled.push(words) });
    screen.getByRole("heading", { name: "What should the fleet do?" });
    fireEvent.click(screen.getByRole("button", { name: EXAMPLE_GOAL }));
    expect(filled).toEqual(["Bring the red box to home base."]);
    screen.getByText("The list of earlier missions, with Replay, comes after the first demo.");
  });

  it("says that it reads the state, or that the Executive is down", () => {
    const { unmount } = show({ mission: null });
    screen.getByText("Reading the mission state ...");
    unmount();
    show({ mission: null, conn: { up: false, since: 900 } });
    screen.getByText("The Executive does not answer.");
    expect(screen.queryByText("Reading the mission state ...")).toBeNull();
  });

  it("says after a minute that the planner still works", () => {
    const log = [row(1, "mission_created", { operator_name: "Sam" })];
    const mission = { mission_id: "m12", state: "planning" };
    const { unmount } = show({ mission, log, now: 1050 });
    screen.getByText("Hive is planning");
    expect(screen.queryByText(/Still planning/)).toBeNull();
    unmount();
    show({ mission, log, now: 1062 });
    screen.getByText("Still planning. After 3 minutes without an answer the mission is suspended.");
  });

  it("asks the open question and sends the answer for it", async () => {
    const question = { question_id: "q7", round: 1, words: "Which box?", choices: ["The red box"] };
    const log = [row(1, "question_asked", { message: question })];
    show({ mission: { mission_id: "m12", state: "clarifying", question }, log });
    expect(screen.getAllByText("Which box?")).toHaveLength(1);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "The red box" })));
    expect(answers).toEqual([["q7", "The red box"]]);
  });

  it("shows one waiting plan with its decision", () => {
    show({ mission: { ...missionStateAt(31), plan: missionPlan() }, log: logEvents().slice(0, 5), plans: [missionPlan()] });
    expect(screen.getAllByRole("region", { name: "Plan 1" })).toHaveLength(1);
    screen.getByRole("button", { name: "Approve plan" });
    expect(screen.queryByText(/Running card/)).toBeNull();
  });

  it("keeps only the newest plan open for a decision", () => {
    const next = { ...missionPlan(), plan_version: 2, digest: "sha256:2" };
    const log = [row(1, "plan_proposed", { message: missionPlan() }), row(2, "plan_proposed", { message: next })];
    show({ mission: { ...missionStateAt(31), plan: next }, log, plans: [missionPlan(), next] });
    screen.getByRole("region", { name: "Plan 1" });
    expect(screen.getAllByRole("button", { name: "Approve plan" })).toHaveLength(1);
    expect(screen.getByRole("region", { name: "Plan 2" }).contains(screen.getByRole("button", { name: "Approve plan" }))).toBe(true);
  });

  it.each(["executing", "recovering", "fresh_look", "suspended", "ending", "ended"])("hands over to the running card in %s", (state) => {
    show({ mission: { mission_id: "m12", state, tasks: [] } });
    screen.getByText(`Running card, ${state}, on`);
  });

  it("shows repairs, the arena check, decisions and notes", () => {
    const log = [
      row(1, "arena_checked", { message: { schema: "x" } }),
      row(2, "plan_approved", { operator_name: "Sam", message: { decision: "approve" } }),
      row(3, "recovery", { reason: "PROOF_FAILED", class: "unknown_outcome" }),
      row(4, "answered", { decided_by: "model" }),
      row(5, "stop_seen"),
    ];
    show({ mission: { mission_id: "m12", state: "executing", tasks: [] }, log });
    screen.getByText("Arena card");
    screen.getByText("Approved by Sam.");
    screen.getByText("Repair: words of recovery");
    screen.getByText("words of answered Answered by the model.");
    screen.getByText("words of stop_seen");
  });

  it("keeps everything on screen while the Executive is down, without buttons to press", () => {
    show({ mission: { ...missionStateAt(31), plan: missionPlan() }, plans: [missionPlan()], conn: { up: false, since: 900 } });
    screen.getByText("The Executive does not answer.");
    expect(screen.getByRole("button", { name: "Approve plan" }).disabled).toBe(true);
    screen.getByText(missionPlan().words);
  });
});
