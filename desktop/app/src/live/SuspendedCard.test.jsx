// @vitest-environment jsdom
// The suspended mission: every cause, the robots that are not ready, Resume and End.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { values, word } from "../api/words.js";
import { caseLines, fleetStatus, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { SuspendedCard } from "./SuspendedCard.jsx";

const ready = { stop: "none", mode: "agent" };
const readyFleet = fleetStatus({ "rover-01": ready, "mule-01": ready, "drone-01": ready });
const now = readyFleet.sent_at + 1;
const lines = caseLines("stop-all").map((line) => line.body).filter(Boolean);
const suspended = lines.find((body) => body.state === "suspended");
const log = lines.filter((body) => body.event && body.seq <= suspended.last_event);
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

const show = (mission = {}, more = {}) =>
  render(<SuspendedCard fleet={readyFleet} log={log} mission={{ ...suspended, ...mission }} now={now} plan={missionPlan()} {...more} />);
const button = (name) => screen.getByRole("button", { name });
const click = (name) => act(async () => fireEvent.click(button(name)));

it.each(values("executive:suspend_cause").map((entry) => entry.value))("%s says why, and what to do first", (cause) => {
  show({ suspend_cause: cause, suspend_robot_id: undefined }, { log: [] });
  const entry = word("executive:suspend_cause", cause);
  expect(screen.getByText(entry.means)).toBeTruthy();
  expect(screen.getByText(`Before you resume: ${entry.before_resume}`)).toBeTruthy();
  expect(button(cause === "person_step" ? "Try again" : "Resume").disabled).toBe(false);
});

it("names the robot of a cause, in its own row, but none for STOP ALL", () => {
  const later = { mission_id: suspended.mission_id, seq: 999, event: "stop_seen", cause: "link_lost", robot_id: "drone-01" };
  show({}, { log: [...log, later], fleet: fleetStatus({ "rover-01": ready, "mule-01": ready, "drone-01": { stop: "confirmed" } }) });
  const line = (cause) => screen.getByText(word("executive:suspend_cause", cause).means).textContent;
  expect(line("stop_all")).toBe(word("executive:suspend_cause", "stop_all").means);
  expect(line("link_lost")).toBe(`drone-01: ${word("executive:suspend_cause", "link_lost").means}`);
});

it("does not ask for the red button of the mule before the step that brings the mule in", () => {
  const off = { mission_id: suspended.mission_id, seq: 999, event: "stop_seen", cause: "physical_stop", robot_id: "mule-01" };
  const fleet = fleetStatus({ "rover-01": { stop: "confirmed" }, "mule-01": { stop: "confirmed" }, "drone-01": ready });
  show({ tasks: missionStateAt(77).tasks }, { log: [...log, off], fleet }); // the mule comes in with t10, which still waits
  expect(screen.queryByText(/mule-01/)).toBeNull();
  expect(screen.queryByText(/Release the button/)).toBeNull();
  expect(screen.getByRole("link", { name: "Re-arm rover-01 in the Fleet tab" })).toBeTruthy();
});

it("keeps Resume closed until every robot is ready, and says where to re-arm it", () => {
  const fleet = fleetStatus({ "rover-01": { stop: "confirmed", mode: "agent" }, "mule-01": ready, "drone-01": { stop: "none", mode: "pilot" } });
  show({}, { fleet });
  expect(button("Resume").disabled).toBe(true);
  expect(screen.getByText("Not every robot is ready.")).toBeTruthy();
  expect(screen.getByText("Stop: Confirmed")).toBeTruthy();
  expect(screen.getByText("Mode: Pilot")).toBeTruthy();
  expect(screen.getByRole("link", { name: "Re-arm rover-01 in the Fleet tab" }).getAttribute("href")).toContain("rover-01");
  expect(screen.getByRole("link", { name: "Hand drone-01 back in the Fleet tab" })).toBeTruthy();
});

it.each([
  ["missing", null, now],
  ["old", readyFleet, readyFleet.sent_at + 60],
])("keeps Resume closed while the fleet status is %s", (_, fleet, at) => {
  show({}, { fleet, now: at });
  expect(button("Resume").disabled).toBe(true);
  expect(screen.getByText("The fleet service does not answer, so the app cannot see whether the robots are ready.")).toBeTruthy();
});

it("resumes, and shows a refusal in the card", async () => {
  show();
  await click("Resume");
  expect(posts).toEqual(["/api/exec/mission/resume"]);
  answer = { status: 409, body: { schema: "hive.exec_refusal/v1", refusal: "robot_stopped", words: "rover-01 is not re-armed." } };
  await click("Resume");
  expect(screen.getByRole("alert").textContent).toContain("rover-01 is not re-armed.");
});

it("counts the unknown results after a restart of the Executive", () => {
  const tasks = [
    { task_id: "t1", state: "interrupted", attempt_state: "unknown" },
    { task_id: "t3", state: "interrupted", attempt_state: "unknown" },
  ];
  const { unmount } = show({ suspend_cause: "executive_restart", tasks }, { log: [] });
  expect(screen.getByText("The Executive restarted. The mission is suspended.")).toBeTruthy();
  expect(screen.getByText("2 tasks have an unknown result.")).toBeTruthy();
  unmount();
  show({ tasks: tasks.slice(0, 1) });
  expect(screen.getByText("1 task has an unknown result.")).toBeTruthy();
});

it("ends the mission after one more question, and stays open when that is refused", async () => {
  show();
  await click("End the mission");
  expect(screen.getByText("This ends the mission. Robots stop where they stand; a drone lands.")).toBeTruthy();
  await click("Back");
  expect(posts).toHaveLength(0);
  await click("End the mission");
  answer = { status: 409, body: { schema: "hive.exec_refusal/v1", refusal: "wrong_state", words: "It has ended already." } };
  await click("Yes, end it");
  expect(screen.getByRole("alert").textContent).toContain("It has ended already.");
  answer = { status: 200, body: missionStateAt(333) };
  await click("Yes, end it");
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("works without a plan and closes its buttons while the Executive is down", () => {
  show({}, { plan: null, disabled: true });
  expect(button("Resume").disabled).toBe(true);
  expect(button("End the mission").disabled).toBe(true);
});
