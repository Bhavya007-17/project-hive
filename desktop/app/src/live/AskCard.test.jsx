// @vitest-environment jsdom
// The Executive's question to the lead: what it says, the message as an answer, the pictures, and the end of the mission.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { means } from "../api/words.js";
import { caseLines, example, missionStateAt } from "../testing/fixtures.js";
import { AskCard } from "./AskCard.jsx";

const { ask } = caseLines("box-not-on-deck").find((line) => line.body?.ask).body;
let posts;
let answer;
beforeEach(() => {
  posts = [];
  answer = { status: 200, body: missionStateAt(77) };
  setName("Sam");
  vi.stubGlobal("fetch", async (path, init) => {
    posts.push({ path, body: JSON.parse(init.body) });
    return new Response(JSON.stringify(answer.body), { status: answer.status });
  });
});
afterEach(() => vi.unstubAllGlobals());

const click = (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));
const field = () => screen.getByLabelText("Write what you see or what to do");

it("says what happened, in the words of the Executive and of the lists", () => {
  render(<AskCard ask={ask} missionId="m12" />);
  expect(screen.getByText("The Executive asks")).toBeTruthy();
  expect(screen.getByText(ask.words)).toBeTruthy();
  expect(screen.getByText(new RegExp(means("executive:reason_code", ask.reason).slice(0, 15)))).toBeTruthy();
  expect(screen.getByText(means("executive:recovery_class", ask.class))).toBeTruthy();
});

it("blames nothing when nothing failed", () => {
  const { ask: open } = example("executive", "mission_state--asks-after-a-rejected-change");
  render(<AskCard ask={open} missionId="m12" />);
  expect(screen.getByText(open.words)).toBeTruthy();
  expect(document.body.textContent).not.toMatch(/undefined|:/);
});

it("names the robot and the task, and shows the pictures", async () => {
  render(<AskCard ask={{ ...ask, robot_id: "drone-01", task_id: "t21", observation_ids: ["o7", "o8"] }} missionId="m12" />);
  expect(screen.getByText("About: drone-01, T21")).toBeTruthy();
  await click("Show what was seen last");
  expect(screen.getAllByRole("img").map((img) => img.getAttribute("src"))).toEqual([
    "/api/exec/missions/m12/frames/o7",
    "/api/exec/missions/m12/frames/o8",
  ]);
});

it("has no picture button without observations", () => {
  render(<AskCard ask={{ ...ask, robot_id: undefined, task_id: undefined, observation_ids: undefined }} missionId="m12" />);
  expect(screen.queryByRole("button", { name: "Show what was seen last" })).toBeNull();
  expect(screen.queryByText(/^About/)).toBeNull();
});

it("sends the answer as a message for now, and clears the field", async () => {
  render(<AskCard ask={ask} missionId="m12" />);
  expect(screen.getByRole("button", { name: "Send the answer" }).disabled).toBe(true);
  fireEvent.change(field(), { target: { value: " The box is on the floor. " } });
  await click("Send the answer");
  expect(posts[0].path).toBe("/api/exec/mission/messages");
  expect(posts[0].body).toMatchObject({ words: "The box is on the floor.", when: "now" });
  expect(field().value).toBe("");
});

it("keeps the words and shows the refusal", async () => {
  answer = { status: 409, body: { schema: "hive.exec_refusal/v1", refusal: "wrong_state", words: "The mission is ending." } };
  render(<AskCard ask={ask} missionId="m12" />);
  fireEvent.change(field(), { target: { value: "Go on." } });
  await click("Send the answer");
  expect(screen.getByRole("alert").textContent).toContain("The mission is ending.");
  expect(field().value).toBe("Go on.");
});

it("ends the mission only after one more question", async () => {
  render(<AskCard ask={ask} missionId="m12" />);
  await click("End the mission");
  expect(posts).toHaveLength(0);
  await click("Yes, end it");
  expect(posts.map((post) => post.path)).toEqual(["/api/exec/mission/end"]);
});

it("closes its buttons while the Executive is down", () => {
  render(<AskCard ask={ask} disabled missionId="m12" />);
  fireEvent.change(field(), { target: { value: "Go on." } });
  expect(screen.getByRole("button", { name: "Send the answer" }).disabled).toBe(true);
  expect(screen.getByRole("button", { name: "End the mission" }).disabled).toBe(true);
});
