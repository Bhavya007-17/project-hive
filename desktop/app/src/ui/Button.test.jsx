// @vitest-environment jsdom
// Tests the button: kinds, click, busy, and the reason shown for a disabled button.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { Button } from "./Button.jsx";

describe("Button", () => {
  it("is a real button of type button and calls onClick", () => {
    const onClick = vi.fn();
    render(<Button onClick={onClick}>Approve</Button>);
    const button = screen.getByRole("button", { name: "Approve" });
    expect(button.getAttribute("type")).toBe("button");
    fireEvent.click(button);
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  it("uses the class of its kind", () => {
    render(
      <>
        <Button kind="primary">A</Button>
        <Button kind="danger">B</Button>
        <Button>C</Button>
        <Button kind="quiet">D</Button>
      </>,
    );
    expect(screen.getByText("A").className).toContain("btn-primary");
    expect(screen.getByText("B").className).toContain("btn-danger");
    expect(screen.getByText("C").className).toContain("btn-secondary");
    expect(screen.getByText("D").className).not.toContain("btn-secondary");
  });

  it("does not click when disabled, and says why", () => {
    const onClick = vi.fn();
    render(
      <Button disabled onClick={onClick} reason="Wait for the plan.">
        Approve
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Approve" });
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
    expect(button.getAttribute("title")).toBe("Wait for the plan.");
    const reason = screen.getByText("Wait for the plan.");
    expect(button.getAttribute("aria-describedby")).toBe(reason.id);
  });

  it("shows no reason while enabled", () => {
    render(<Button reason="Wait for the plan.">Approve</Button>);
    expect(screen.queryByText("Wait for the plan.")).toBeNull();
    expect(screen.getByRole("button").getAttribute("title")).toBeNull();
  });

  it("is busy: spinner, disabled, no click", () => {
    const onClick = vi.fn();
    render(
      <Button busy onClick={onClick}>
        Send
      </Button>,
    );
    const button = screen.getByRole("button", { name: "Send" });
    expect(button.disabled).toBe(true);
    expect(button.getAttribute("aria-busy")).toBe("true");
    expect(button.querySelector("svg")).not.toBeNull();
    fireEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });

  it("passes other attributes on", () => {
    render(<Button aria-label="Stop the rover" data-x="1">S</Button>);
    expect(screen.getByRole("button", { name: "Stop the rover" }).getAttribute("data-x")).toBe("1");
  });
});
