// @vitest-environment jsdom
// The loading of the mule: its steps, the holder of the deck, and the two rights a person may free.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { missionPlan, missionStateAt } from "../testing/fixtures.js";
import { HandoffCard } from "./HandoffCard.jsx";
import { deckHandoff } from "./liveModel.js";

let posts;
let answer;
beforeEach(() => {
  posts = [];
  answer = { status: 200, body: missionStateAt(77) };
  setName("Sam");
  vi.stubGlobal("fetch", async (path) => {
    posts.push(path);
    return new Response(JSON.stringify(answer.body), { status: answer.status });
  });
});
afterEach(() => vi.unstubAllGlobals());

const deck = { grant_id: "g1", resource: "mule_deck", robot_id: "rover-01", holder: "a15" };
const motion = { grant_id: "g2", resource: "motion", robot_id: "mule-01", holder: "a14" };
const tasksWith = (attempt_state, state = "running") => [
  { task_id: "t13", state: "done" },
  { task_id: "t14", state: "done" },
  { task_id: "t15", state, attempt_id: "a15", attempt_state },
];
function show(mission, more = {}) {
  const { tasks } = deckHandoff(missionPlan(), mission.tasks, mission.grants);
  return render(<HandoffCard grants={mission.grants} mission={mission} tasks={tasks} {...more} />);
}
const click = (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

it("shows the steps as one row and who holds the deck", () => {
  show({ state: "executing", tasks: tasksWith("working"), grants: [deck] });
  expect(screen.getAllByRole("listitem").map((item) => item.querySelector("p").textContent)).toEqual(["T13 done", "T14 done", "T15 running"]);
  expect(screen.getByText("rover-01 holds the deck.")).toBeTruthy();
  expect(screen.queryByRole("button")).toBeNull();
});

it("says when nobody holds the deck", () => {
  show({ state: "executing", tasks: [{ task_id: "t13", state: "running" }], grants: [] });
  expect(screen.getByText("Nobody holds the deck.")).toBeTruthy();
  expect(screen.getByText("T15 not reported")).toBeTruthy();
});

it("frees a stuck deck after one more question", async () => {
  show({ state: "recovering", tasks: tasksWith("failed", "failed"), grants: [deck], ask: { reason: "PROOF_FAILED" } });
  expect(screen.getByText("It is stuck: needs a person.")).toBeTruthy();
  await click("Release the deck");
  expect(screen.getByText("Only when rover-01 is still and nothing hangs in the gripper.")).toBeTruthy();
  expect(posts).toHaveLength(0);
  await click("Yes, release it");
  expect(posts).toHaveLength(1);
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("goes back without freeing anything", async () => {
  show({ state: "recovering", tasks: tasksWith("unknown"), grants: [deck] });
  await click("Release the deck");
  await click("Back");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(posts).toHaveLength(0);
});

it("shows the words of the Executive when it is not safe", async () => {
  answer = { status: 409, body: { schema: "hive.exec_refusal/v1", refusal: "not_safe_to_free", words: "The gripper still holds something." } };
  show({ state: "recovering", tasks: tasksWith("failed"), grants: [deck] });
  await click("Release the deck");
  await click("Yes, release it");
  expect(screen.getByRole("alert").textContent).toContain("The gripper still holds something.");
});

it("frees the right to move only while the mission is suspended", async () => {
  const mission = { tasks: tasksWith("unknown", "interrupted"), grants: [motion] };
  const { unmount } = show({ ...mission, state: "executing" });
  expect(screen.queryByRole("button")).toBeNull();
  unmount();
  show({ ...mission, state: "suspended" });
  await click("Release the right to move");
  expect(screen.getByText("Is mule-01 really off and standing still?")).toBeTruthy();
  await click("Yes, release it");
  expect(posts).toHaveLength(1);
});

it("stays small when only a right is left", () => {
  render(<HandoffCard disabled grants={[motion]} mission={{ state: "suspended", tasks: [] }} tasks={[]} />);
  expect(screen.getByText("Rights that are still held")).toBeTruthy();
  expect(screen.queryByText(/the deck/)).toBeNull();
  expect(screen.getByRole("button", { name: "Release the right to move" }).disabled).toBe(true);
});
