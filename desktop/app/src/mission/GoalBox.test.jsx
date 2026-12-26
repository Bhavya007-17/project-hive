// @vitest-environment jsdom
// Tests the goal box: when it sends, what it sends, and that a refusal keeps the words.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RequestError } from "../api/request.js";
import { GoalBox } from "./GoalBox.jsx";

const running = { mission_id: "m12", state: "executing" };

function setup(props = {}) {
  const sent = [];
  const onStart = async (words) => sent.push(["start", words]);
  const onMessage = async (words, when) => sent.push(["message", words, when]);
  render(<GoalBox block={null} mission={{ state: "ended" }} onMessage={onMessage} onStart={onStart} {...props} />);
  return { sent, box: screen.getByRole("textbox") };
}

const type = (box, value) => fireEvent.change(box, { target: { value } });
const press = async (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

describe("GoalBox", () => {
  it("sends the goal with Enter and empties itself", async () => {
    const { sent, box } = setup();
    type(box, "  Bring the red box to home base.  ");
    await act(async () => fireEvent.keyDown(box, { key: "Enter" }));
    expect(sent).toEqual([["start", "Bring the red box to home base."]]);
    expect(box.value).toBe("");
  });

  it("does not send with Shift+Enter, while a word is composed, or without words", async () => {
    const { sent, box } = setup();
    fireEvent.keyDown(box, { key: "Enter" });
    type(box, "Bring");
    fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
    fireEvent.keyDown(box, { key: "Enter", isComposing: true });
    expect(sent).toEqual([]);
    expect(box.value).toBe("Bring");
  });

  it("keeps the words and shows the refusal beside the button", async () => {
    const onStart = async () => {
      throw new RequestError({ kind: "refused", status: 503, service: "exec", code: "planner_down", words: "The planner does not answer." });
    };
    const { box } = setup({ onStart });
    type(box, "Bring the red box");
    await press("Send goal");
    expect(screen.getByRole("alert").textContent).toContain("The planner does not answer.");
    expect(box.value).toBe("Bring the red box");
  });

  it("is closed with a reason", () => {
    const { box } = setup({ block: { reason: "Hive is planning." } });
    expect(box.disabled).toBe(true);
    expect(screen.getByRole("status").textContent).toBe("Hive is planning.");
    expect(screen.getByRole("button", { name: "Send goal" }).disabled).toBe(true);
  });

  it("asks when a message counts while the mission runs", async () => {
    const { sent, box } = setup({ mission: running });
    type(box, "Leave the gray box");
    expect(screen.getByRole("button", { name: "Send now" }).title).toBe("Holds the robots and plans again");
    await press("Send after this stage");
    type(box, "Stop looking");
    await press("Send now");
    expect(sent).toEqual([
      ["message", "Leave the gray box", "next_stage"],
      ["message", "Stop looking", "now"],
    ]);
  });

  it("limits the length and shows the count near the limit", async () => {
    const { box } = setup();
    expect(box.maxLength).toBe(500);
    expect(screen.queryByText(/characters/)).toBeNull();
    type(box, "x".repeat(480));
    await waitFor(() => screen.getByText("480 of 500 characters"));
  });

  it("says what version 1 understands", () => {
    setup();
    screen.getByText("Version 1 understands an object's kind, color and size only.");
  });
});
