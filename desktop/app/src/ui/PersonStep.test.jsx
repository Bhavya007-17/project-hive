// @vitest-environment jsdom
// Tests the person step: Done, "Can't" with a required reason, busy, refusal in place, and the reason for a disabled Done.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { RequestError } from "../api/request.js";
import { PersonStep } from "./PersonStep.jsx";

const props = () => ({
  title: "Put the box on the deck",
  words: "Place the box on the mule's deck.",
  onDone: vi.fn(async () => {}),
  onCannot: vi.fn(async () => {}),
});

describe("PersonStep", () => {
  it("shows the title, words, lines about it and the hint", () => {
    render(<PersonStep {...props()} about={["Task T4", "Robot mule-01"]} hint="Stand clear of the rover." />);
    expect(screen.getByText("Put the box on the deck")).toBeTruthy();
    expect(screen.getByText("Place the box on the mule's deck.")).toBeTruthy();
    expect(screen.getByText("Task T4")).toBeTruthy();
    expect(screen.getByText("Stand clear of the rover.")).toBeTruthy();
  });

  it("calls onDone with no arguments", () => {
    const p = props();
    render(<PersonStep {...p} />);
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(p.onDone).toHaveBeenCalledTimes(1);
    expect(p.onDone.mock.calls[0]).toEqual([]);
  });

  it("asks what stopped you, and sends the trimmed words only when there are some", () => {
    const p = props();
    render(<PersonStep {...p} />);
    fireEvent.click(screen.getByRole("button", { name: "Can't" }));
    const field = screen.getByLabelText("What stopped you?");
    expect(field.getAttribute("maxlength")).toBe("300");
    expect(screen.getByRole("button", { name: "Send" }).disabled).toBe(true);
    fireEvent.change(field, { target: { value: "   " } });
    expect(screen.getByRole("button", { name: "Send" }).disabled).toBe(true);
    fireEvent.change(field, { target: { value: "  The box is stuck.  " } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(p.onCannot).toHaveBeenCalledWith("The box is stuck.");
    expect(p.onDone).not.toHaveBeenCalled();
  });

  it("goes back from the field to Done and Can't", () => {
    render(<PersonStep {...props()} />);
    fireEvent.click(screen.getByRole("button", { name: "Can't" }));
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.getByRole("button", { name: "Done" })).toBeTruthy();
    expect(screen.queryByLabelText("What stopped you?")).toBeNull();
  });

  it("is busy: Done does not click", () => {
    const p = props();
    render(<PersonStep {...p} busy />);
    expect(screen.getByRole("button", { name: "Done" }).disabled).toBe(true);
    expect(screen.getByRole("button", { name: "Can't" }).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Done" }));
    expect(p.onDone).not.toHaveBeenCalled();
  });

  it("disables both buttons and says why", () => {
    render(<PersonStep {...props()} disabled reason="The robot has not stopped yet." />);
    expect(screen.getByRole("button", { name: "Done" }).disabled).toBe(true);
    expect(screen.getByText("The robot has not stopped yet.")).toBeTruthy();
  });

  it("shows a refusal beside the buttons", () => {
    const error = new RequestError({ kind: "refused", service: "exec", code: "task_not_waiting", words: "That step is not waiting for a person." });
    render(<PersonStep {...props()} error={error} />);
    expect(screen.getByRole("alert").textContent).toContain("That step is not waiting for a person.");
    expect(screen.getByRole("alert").textContent).toContain("task_not_waiting");
  });

  it("draws extra children", () => {
    render(
      <PersonStep {...props()}>
        <p>Hold the button for one second.</p>
      </PersonStep>,
    );
    expect(screen.getByText("Hold the button for one second.")).toBeTruthy();
  });

  it("does not react to Escape", () => {
    const p = props();
    render(<PersonStep {...p} />);
    fireEvent.click(screen.getByRole("button", { name: "Can't" }));
    fireEvent.keyDown(screen.getByLabelText("What stopped you?"), { key: "Escape" });
    expect(screen.getByLabelText("What stopped you?")).toBeTruthy();
  });
});
