// @vitest-environment jsdom
// One task: every state and every attempt state, the reason of a failure, and lines without a task.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { label, means, values } from "../api/words.js";
import { missionPlan } from "../testing/fixtures.js";
import { TaskLine } from "./TaskLine.jsx";

vi.mock("../mission/planText.js", () => ({ checkWords: (check) => `Check ${check.pred}` }));

const [task] = missionPlan().tasks;
const show = (line, more = {}) => render(<TaskLine line={line && { task_id: "t1", ...line }} missionId="m12" now={10} task={task} {...more} />);
const toneOf = (text) => /text-(live|warn|danger|muted|faint|coral)/.exec(screen.getByText(text).closest("[class*='text-']").className)?.[1];

describe("task states", () => {
  const tones = { waiting: "faint", running: "coral", done: "live", failed: "danger", interrupted: "warn", skipped: "faint" };

  it("has a tone for every value of the list", () => {
    expect(values("executive:task_state").map((entry) => entry.value).sort()).toEqual(Object.keys(tones).sort());
  });

  it.each(Object.entries(tones))("%s is %s", (state, tone) => {
    show({ state });
    expect(toneOf(label("executive:task_state", state))).toBe(tone);
  });

  it("shows a value it does not know in warn, and a missing line as not reported", () => {
    const { unmount } = show({ state: "sleeping" });
    expect(toneOf("Sleeping")).toBe("warn");
    unmount();
    show(null);
    expect(toneOf("not reported")).toBe("warn");
  });
});

describe("attempt states", () => {
  const tones = { submitted: "muted", working: "coral", input_required: "warn", failed: "danger", rejected: "danger", canceled: "muted" };

  it.each(Object.entries(tones))("%s is %s", (attempt_state, tone) => {
    show({ state: "running", attempt_state });
    expect(toneOf(label("executive:attempt_state", attempt_state))).toBe(tone);
  });

  it("shows an unknown result as unknown, never as failed", () => {
    show({ state: "interrupted", attempt_state: "unknown" });
    expect(toneOf("Unknown. Not failed.")).toBe("warn");
  });

  it("does not call a finished attempt done before the proof is accepted", () => {
    const { unmount } = show({ state: "running", attempt_state: "completed" });
    expect(toneOf("Says it is done, proof not accepted yet")).toBe("warn");
    unmount();
    const { unmount: next } = show({ state: "interrupted", attempt_state: "completed" });
    expect(toneOf("Completed")).toBe("muted");
    next();
    show({ state: "done", attempt_state: "completed" });
    expect(screen.queryByText("Completed")).toBeNull();
  });
});

it("says why a task failed, with the class of the failure", () => {
  show({ state: "failed", reason: "OBJECT_LOST" });
  expect(screen.getByText(new RegExp(means("executive:reason_code", "OBJECT_LOST").slice(0, 20)))).toBeTruthy();
  expect(screen.getByText(means("executive:recovery_class", "world_changed"))).toBeTruthy();
});

it("says when the reason is missing, and shows none for an interrupted task", () => {
  const { unmount } = show({ state: "failed" });
  expect(screen.getByText("The reason is not reported.")).toBeTruthy();
  unmount();
  show({ state: "interrupted", reason: "OBJECT_LOST" });
  expect(screen.queryByText(/Object lost/)).toBeNull();
});

it("names a person, and a task that is not in the plan", () => {
  const { unmount } = show({ state: "running" }, { task: { ...task, kind: "person" } });
  expect(screen.getByText("A person")).toBeTruthy();
  unmount();
  show({ state: "running", task_id: "t42" }, { task: null });
  expect(screen.getByText("T42")).toBeTruthy();
  expect(screen.getByText("This task is not in the plan on this screen.")).toBeTruthy();
});

it("opens Why with a title that says which task it is about", () => {
  const onWhy = vi.fn();
  const evidence = [{ observation_id: "o1", robot_id: "rover-01", sensor: "lidar", captured_at: 5 }];
  const proof = { verdict: "proved", checks: [{ check: { pred: "still", args: ["rover-01"] }, verdict: "proved", anchor_at: 4, evidence }] };
  show({ state: "done", proof }, { onWhy });
  fireEvent.click(screen.getByRole("button", { name: "Why?" }));
  expect(onWhy.mock.calls[0][0].title).toBe(`m12 T1: ${task.words}`);
  expect(onWhy.mock.calls[0][0].evidence).toHaveLength(1);
});
