// @vitest-environment jsdom
// Tests the question card: a choice, a typed answer, a refusal and the last round.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ClarificationCard } from "./ClarificationCard.jsx";

const question = { question_id: "q1", round: 1, words: "Which box do you mean?", choices: ["The red box", "The gray box"] };

function setup(change = {}, props = {}) {
  const answers = [];
  const onAnswer = async (words) => answers.push(words);
  render(<ClarificationCard onAnswer={onAnswer} question={{ ...question, ...change }} {...props} />);
  return answers;
}
const press = async (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

describe("ClarificationCard", () => {
  it("answers with a choice, once", async () => {
    const answers = setup();
    screen.getByText("Which box do you mean?");
    await press("The red box");
    await press("The gray box");
    expect(answers).toEqual(["The red box"]);
    expect(screen.getByRole("status").textContent).toBe("Answer sent.");
  });

  it("answers with typed words", async () => {
    const answers = setup({ choices: [] });
    expect(screen.queryByRole("group", { name: "Choices" })).toBeNull();
    expect(screen.getByRole("button", { name: "Send answer" }).disabled).toBe(true);
    const input = screen.getByRole("textbox", { name: "Your answer" });
    expect(input.maxLength).toBe(300);
    fireEvent.change(input, { target: { value: "  The one by the wall " } });
    await act(async () => fireEvent.submit(input.form));
    expect(answers).toEqual(["The one by the wall"]);
  });

  it("keeps the typed answer after a refusal and lets the person try again", async () => {
    const onAnswer = async () => {
      throw new Error("This question is closed.");
    };
    setup({}, { onAnswer });
    const input = screen.getByRole("textbox", { name: "Your answer" });
    fireEvent.change(input, { target: { value: "The red one" } });
    await press("Send answer");
    expect(screen.getByRole("alert").textContent).toContain("This question is closed.");
    expect(input.value).toBe("The red one");
    expect(screen.getByRole("button", { name: "Send answer" }).disabled).toBe(false);
  });

  it("draws two equal choices", () => {
    setup({ choices: ["Same", "Same"] });
    expect(screen.getAllByRole("button", { name: "Same" })).toHaveLength(2);
  });

  it("warns in the last round only", () => {
    setup({ round: 2 });
    expect(screen.queryByText(/last question/)).toBeNull();
    setup({ round: 3 });
    screen.getByText("This is the last question. Without a clear goal the mission ends.");
  });

  it("takes no answer while the Executive is down", () => {
    setup({}, { disabled: true });
    for (const button of screen.getAllByRole("button")) expect(button.disabled).toBe(true);
  });
});
