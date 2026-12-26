// @vitest-environment jsdom
// The proof of a task: verdicts, measured values, evidence with its age, and the way to the pictures.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { logEvents } from "../testing/fixtures.js";
import { ProofLine } from "./ProofLine.jsx";

vi.mock("../mission/planText.js", () => ({ checkWords: (check) => `Check ${check.pred}` }));

const at = 1000;
const entry = (more = {}) => ({
  check: { pred: "at", args: ["rover-01"], fresh: { after: "move_end", max_age: "M-age-telemetry" } },
  verdict: "proved",
  anchor_at: at,
  evidence: [{ observation_id: "o1", robot_id: "rover-01", sensor: "lidar", captured_at: at + 2.7, has_picture: false }],
  ...more,
});
const open = () => fireEvent.click(screen.getByRole("button", { name: /^Checks/ }));
const proof = (verdict, ...checks) => ({ attempt_id: "a1", robot_id: "rover-01", verdict, checks });

it("shows the check, what was measured against the limit, and who saw it when", () => {
  render(<ProofLine now={at + 10} proof={proof("proved", entry({ value: 0.042, limit: 0.1, unit: "m", words: "It stands on its place." }))} />);
  expect(screen.queryByText("Check at")).toBeNull();
  open();
  expect(screen.getByText("Check at")).toBeTruthy();
  expect(screen.getByText("Measured 0.042 m, limit 0.1 m")).toBeTruthy();
  expect(screen.getByText("It stands on its place.")).toBeTruthy();
  expect(screen.getByText("rover-01, lidar, 2.7 s after move end (7 s ago)")).toBeTruthy();
  expect(screen.getAllByText("Proved")).toHaveLength(2);
});

it.each([
  ["rad", 0.3, 0.175, "Measured 17.2°, limit 10.0°"],
  ["rad/s", 0.1, 0.05, "Measured 5.7°/s, limit 2.9°/s"],
])("shows an angle in %s as degrees", (unit, value, limit, words) => {
  render(<ProofLine now={at} proof={proof("failed", entry({ verdict: "failed", value, limit, unit }))} />);
  expect(screen.getByText(words)).toBeTruthy();
});

it("never shows unproven as failed", () => {
  const { container } = render(<ProofLine now={at} proof={proof("unproven", entry({ verdict: "unproven", evidence: [] }))} />);
  expect(screen.getAllByText("Unproven, not shown yet")).toHaveLength(2);
  expect(container.querySelector(".text-warn")).toBeTruthy();
  expect(container.querySelector(".text-danger")).toBeNull();
  expect(container.textContent).not.toMatch(/failed/i);
});

it("shows a failed check as failed, and evidence from before the event as too early", () => {
  const early = { observation_id: "o1", robot_id: "rover-01", sensor: "lidar", captured_at: at - 90 };
  const { container } = render(<ProofLine now={at} proof={proof("failed", entry({ verdict: "failed", evidence: [early] }))} />);
  expect(container.querySelector(".text-danger")).toBeTruthy();
  expect(screen.getByText(/1 min 30 s before move end/)).toBeTruthy();
});

it("gives the evidence to Why, and has no Why without evidence", () => {
  const onWhy = vi.fn();
  const { rerender } = render(<ProofLine now={at} onWhy={onWhy} proof={proof("proved", entry())} />);
  fireEvent.click(screen.getByRole("button", { name: "Why?" }));
  expect(onWhy.mock.calls[0][0]).toMatchObject([{ observationId: "o1", robotId: "rover-01", hasPicture: false }]);
  rerender(<ProofLine now={at} onWhy={onWhy} proof={proof("unproven", entry({ verdict: "unproven", evidence: [] }))} />);
  expect(screen.queryByRole("button", { name: "Why?" })).toBeNull();
});

it("shows the objection of the judge model", () => {
  const objection = { model: "judge-1", words: "The box looks gray.", observation_ids: ["o9"] };
  render(<ProofLine now={at} proof={{ ...proof("unproven", entry({ evidence: [] })), objection }} />);
  expect(screen.getByText("The judge model judge-1 objects: The box looks gray.")).toBeTruthy();
});

it("draws every proof of the shared mission, and nothing without one", () => {
  const all = logEvents().filter((event) => event.event === "proof");
  for (const { message } of all) {
    const { container, unmount } = render(<ProofLine now={message.checks[0].anchor_at} proof={message} />);
    if (message.verdict === "proved") open();
    expect(within(container).getAllByRole("listitem")).toHaveLength(message.checks.length);
    expect(container.textContent).not.toMatch(/undefined|NaN/);
    unmount();
  }
  expect(render(<ProofLine now={0} proof={null} />).container.innerHTML).toBe("");
});
