// @vitest-environment jsdom
// The line for a repair: what it says, and which buttons the newest one has while the mission goes on.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { means } from "../api/words.js";
import { caseLines, missionStateAt } from "../testing/fixtures.js";
import { RepairNotice } from "./RepairNotice.jsx";

const stops = vi.hoisted(() => []);
vi.mock("../stop/useStop.js", () => ({ stopAll: () => stops.push("all") }));

const events = (id) => caseLines(id).filter((line) => line.body?.event === "recovery").map((line) => line.body);
const [inside] = events("grip-fails");
const byCode = events("box-not-on-deck").at(-1);
let posts;
let answer;
beforeEach(() => {
  stops.length = 0;
  posts = [];
  answer = { status: 200, body: missionStateAt(77) };
  setName("Sam");
  vi.stubGlobal("fetch", async (path, init) => {
    posts.push({ path, body: JSON.parse(init.body) });
    return new Response(JSON.stringify(answer.body), { status: answer.status });
  });
});
afterEach(() => vi.unstubAllGlobals());

function put({ event, state = "executing", later = [], up = true }) {
  const mission = { ...missionStateAt(77), mission_id: event.mission_id, state, budgets_left: [{ margin: "M-budget-look-repeat", left: 1 }] };
  setSlices({ mission, log: [event, ...later], conn: { ...getStore().conn, exec: { up, since: 0 } } });
}
const show = (event) => render(<RepairNotice event={event} now={event.at + 4} />);
const click = (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

it("says what happened, what it did, and what is left", () => {
  put({ event: inside });
  show(inside);
  expect(screen.getByText("Applied inside your approval")).toBeTruthy();
  expect(screen.getByText(inside.words)).toBeTruthy();
  expect(screen.getByText(means("executive:recovery_class", inside.class))).toBeTruthy();
  expect(screen.getByText("Repairs of this kind left: 1")).toBeTruthy();
  expect(screen.getByText(/4 s ago/)).toBeTruthy();
});

it("stops every robot with one click, also while the Executive is down", async () => {
  put({ event: inside, up: false });
  show(inside);
  expect(screen.getByRole("button", { name: "Hold and ask me" }).disabled).toBe(true);
  await click("Stop");
  expect(stops).toEqual(["all"]);
  expect(posts).toHaveLength(0);
});

it("holds the mission with the words of the button", async () => {
  put({ event: inside });
  show(inside);
  await click("Hold and ask me");
  expect(posts[0].path).toBe("/api/exec/mission/suspend");
  expect(posts[0].body.words).toBe("Hold and ask me");
});

it("shows the refusal of the hold in the notice", async () => {
  answer = { status: 409, body: { schema: "hive.exec_refusal/v1", refusal: "wrong_state", words: "The mission is ending." } };
  put({ event: inside });
  show(inside);
  await click("Hold and ask me");
  expect(screen.getByRole("alert").textContent).toContain("The mission is ending.");
});

it.each([
  ["the mission does not run", { state: "suspended" }],
  ["a newer repair has come", { later: [{ ...inside, seq: inside.seq + 5 }] }],
])("has no buttons when %s", (_, more) => {
  put({ event: inside, ...more });
  show(inside);
  expect(screen.queryByRole("button")).toBeNull();
});

it("has no buttons and no budget for a repair of another mission", () => {
  put({ event: inside });
  setSlices({ mission: { ...missionStateAt(77), mission_id: "m99" } });
  show(inside);
  expect(screen.queryByRole("button")).toBeNull();
  expect(screen.queryByText(/left/)).toBeNull();
});

it("says who decided when it was outside the approval", () => {
  put({ event: byCode, state: "recovering" });
  const { unmount } = show(byCode);
  expect(screen.getByText("Something went wrong")).toBeTruthy();
  expect(screen.getByText("Hive decided this from facts.")).toBeTruthy();
  unmount();
  const { unmount: next } = show({ ...byCode, decided_by: "model" });
  expect(screen.getByText("The Executive's model decided this.")).toBeTruthy();
  next();
  show({ ...byCode, decided_by: "lead", operator_name: "Ana" });
  expect(screen.getByText("Decided by Ana.")).toBeTruthy();
});
