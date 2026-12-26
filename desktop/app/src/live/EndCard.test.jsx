// @vitest-environment jsdom
// The end of a mission: the reason, the goal, the duration, the whole checklist and the log.
import { render, screen, within } from "@testing-library/react";
import { expect, it } from "vitest";
import { means, values } from "../api/words.js";
import { caseLines, logEvents, missionStateAt } from "../testing/fixtures.js";
import { EndCard } from "./EndCard.jsx";

const mission = missionStateAt(333);
const log = logEvents();
const rows = () => within(screen.getByRole("list", { name: "End checklist" })).getAllByRole("listitem");

it("shows how the shared mission ended", () => {
  render(<EndCard log={log} mission={mission} />);
  expect(screen.getByText(log.find((event) => event.event === "ended").words).className).toContain("text-live");
  const goal = log.find((event) => event.event === "mission_created").message.words;
  expect(screen.getByText(`Goal: ${goal}`)).toBeTruthy();
  expect(screen.getByText(/^Duration: \d+ (s|min)/)).toBeTruthy();
  expect(rows()).toHaveLength(14);
  const link = screen.getByRole("link", { name: "Download the log" });
  expect(link.getAttribute("href")).toBe(`/api/exec/missions/${mission.mission_id}/export`);
  expect(screen.getByText("Type a new goal below.")).toBeTruthy();
});

it("shows each result with its word and tone, and a missing point as not reported", () => {
  const [a, b, c] = values("executive:end_point").map((entry) => entry.value);
  const points = [
    { point: a, result: "done", words: "It never moved." },
    { point: b, result: "needs_person", words: "Pick the box up." },
    { point: c, result: "unknown" },
  ];
  render(<EndCard log={[]} mission={{ mission_id: "m1", end: { reason: "ended_by_lead", points } }} />);
  const [first, second, third, fourth] = rows();
  expect(within(first).getByText("Done").className).toContain("text-live");
  expect(within(first).getByText("It never moved.").className).toContain("text-muted");
  expect(within(second).getByText("Needs person").className).toContain("text-warn");
  expect(within(second).getByText("Pick the box up.").className).toContain("text-warn");
  expect(within(third).getByText("Unknown").className).toContain("text-warn");
  expect(within(fourth).getByText("not reported").className).toContain("text-warn");
  expect(screen.getByText("Duration: not reported")).toBeTruthy();
});

it.each(values("executive:end_reason").map((entry) => entry.value))("%s is live only when the goal is reached", (reason) => {
  const points = [{ point: "box_state", result: "done" }];
  render(<EndCard log={[]} mission={{ mission_id: "m1", end: { reason, points } }} />);
  expect(screen.getByText(means("executive:end_reason", reason)).className.includes("text-live")).toBe(reason === "done");
});

it.each([
  ["the box needs a person", [{ point: "box_state", result: "needs_person", words: "A person checks where it is." }]],
  ["the box was never touched", [{ point: "box_state", result: "done", words: "The box was never touched. It stands in its place." }]],
  ["the point is missing", []],
])("does not call the goal proved when the plan is done without that: %s", (_, points) => {
  const words = "The plan is done, but not every check of the goal is proved.";
  const mission = { mission_id: "m1", end: { reason: "done", points } };
  const { rerender } = render(<EndCard log={[{ mission_id: "m1", event: "ended", at: 5, words }]} mission={mission} />);
  expect(screen.getByText(words).className).toContain("text-warn");
  expect(screen.queryByText(means("executive:end_reason", "done"))).toBeNull();
  rerender(<EndCard log={[]} mission={mission} />); // the row has not come yet
  expect(screen.getByText(means("executive:end_reason", "done")).className).toContain("text-warn");
});

it.each(["answered", "goal_refused", "not_clear", "no_valid_plan"])("%s: says it in the words of the row that began the end", (reason) => {
  const words = "Three robots: a drone, a rover and a mule.";
  const row = (event, more) => ({ mission_id: "m1", event, at: 5, ...more });
  render(<EndCard log={[row("mission_created", { message: { words: "How many robots?" } }), row("ending", { words }), row("ended")]} mission={{ mission_id: "m1", end: { reason, points: [] } }} />);
  expect(screen.getByText(words)).toBeTruthy();
  const headline = screen.getByText(means("executive:end_reason", reason));
  expect(headline.className.includes("text-warn")).toBe(reason !== "answered"); // an answer is nothing to worry about
});

it("does not repeat why the end began when the headline says it", () => {
  const words = "The search ended without a red box. The end checklist begins.";
  render(<EndCard log={[{ mission_id: "m1", event: "ending", words }]} mission={{ mission_id: "m1", end: { reason: "object_not_found", points: [] } }} />);
  expect(screen.queryByText(words)).toBeNull();
});

it.each(["box-not-on-deck", "robot-changed", "nothing-red"])("draws the end of case %s", (id) => {
  const bodies = caseLines(id).map((line) => line.body).filter(Boolean);
  const ended = bodies.find((body) => body.state === "ended");
  const { container } = render(<EndCard log={bodies.filter((body) => body.event)} mission={ended} />);
  expect(rows()).toHaveLength(14);
  expect(container.textContent).not.toMatch(/undefined|NaN/);
});

it("survives a state without its end", () => {
  render(<EndCard log={undefined} mission={{ mission_id: "m1" }} />);
  expect(screen.getByText("The reason is not reported.")).toBeTruthy();
});
