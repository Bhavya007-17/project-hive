// @vitest-environment jsdom
// Tests the questions of a review: which answers each kind offers, taking one back, and the warnings.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { label } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import { ReviewItems, Warnings } from "./ReviewItems.jsx";

const bundle = example("onboarding", "review_bundle--rover");
const answerName = (value) => label("onboarding:item_answer", value);
const conflict = {
  item_id: "q2",
  kind: "conflict",
  asks: "Which wheelbase is right?",
  about: "base.wheelbase",
  skills: [],
  choices: [
    { choice: "a", says: "0.16 m", source: { kind: "code_line", input: "code1", file: "src/base_driver.py", lines: [88, 88], quote: "WHEELBASE = 0.16" } },
    { choice: "b", says: "0.18 m", source: { kind: "code_line", input: "code1", file: "config/base.yaml", lines: [4, 4] } },
  ],
};

function Desk({ items, onShow, seen }) {
  const [answers, setAnswers] = useState({});
  seen.answers = answers;
  return <ReviewItems answers={answers} items={items} onAnswer={(id, given) => setAnswers({ ...answers, [id]: given })} onShow={onShow} />;
}

const draw = (items, onShow) => {
  const seen = {};
  render(<Desk items={items} onShow={onShow} seen={seen} />);
  return seen;
};
const press = (name) => fireEvent.click(screen.getByRole("button", { name }));

describe("ReviewItems", () => {
  it("shows what is asked, what it blocks and the answers that fit", () => {
    const seen = draw(bundle.questions);
    expect(screen.getByRole("heading", { name: "Is the topic /grip the command input of the gripper?" })).toBeTruthy();
    expect(screen.getByText(/Without a yes these stay blocked: Pick, Place/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: answerName("opt_in") })).toBeNull();
    press(answerName("confirm"));
    expect(seen.answers).toEqual({ q1: { answer: "confirm" } });
    expect(screen.getByRole("button", { name: answerName("confirm") }).getAttribute("aria-pressed")).toBe("true");
  });

  it("takes an answer back on the second press", () => {
    const seen = draw(bundle.questions);
    press(answerName("confirm"));
    press(answerName("confirm"));
    expect(seen.answers.q1).toBeNull();
  });

  it("offers each value of a conflict with its source", () => {
    const seen = draw([conflict]);
    expect(screen.getByText("base_driver.py:88")).toBeTruthy();
    press("Choose 0.18 m");
    expect(seen.answers.q2).toEqual({ answer: "choose", choice: "b" });
    press("Choose 0.16 m");
    expect(seen.answers.q2).toEqual({ answer: "choose", choice: "a" });
    press("Show the lines");
    expect(screen.getByText("text from the robot's code")).toBeTruthy();
    expect(screen.getByText("WHEELBASE = 0.16")).toBeTruthy();
  });

  it("offers to test a converter only for a converter", () => {
    draw([{ item_id: "q3", kind: "glue", asks: "Use this converter?", skills: ["pick"] }]);
    expect(screen.getByRole("button", { name: answerName("opt_in") })).toBeTruthy();
  });

  it("links to what it is about only when a pane has it", () => {
    const open = vi.fn();
    draw([conflict, bundle.questions[0]], (item) => (item.item_id === "q2" ? open : null));
    const groups = screen.getAllByRole("listitem");
    fireEvent.click(within(groups[0]).getByRole("button", { name: "Show what it is about" }));
    expect(open).toHaveBeenCalledOnce();
    expect(within(groups[1]).queryByRole("button", { name: "Show what it is about" })).toBeNull();
  });

  it("says when nothing is open", () => {
    draw([]);
    expect(screen.getByText("No open questions")).toBeTruthy();
  });
});

describe("Warnings", () => {
  it("shows the place of a warning, with the file name when it is known", () => {
    const { rerender } = render(<Warnings bundle={bundle} inputs={[{ id: "param1", path: "config/base.yaml" }]} />);
    expect(screen.getByText("A Wi-Fi password was hidden.")).toBeTruthy();
    expect(screen.getByText("config/base.yaml, line 12")).toBeTruthy();
    rerender(<Warnings bundle={{ ...bundle, warnings: [], constants_changed: ["M-speed is 0.2 now."] }} />);
    expect(screen.getByText("M-speed is 0.2 now.")).toBeTruthy();
    rerender(<Warnings bundle={{ ...bundle, warnings: [] }} />);
    expect(screen.getByText("No warnings")).toBeTruthy();
  });
});
