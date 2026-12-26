// @vitest-environment jsdom
// Tests the toasts: last four, notes go after 5 s, errors stay until dismissed.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ToastRegion, clearToasts, toast } from "./Toasts.jsx";

afterEach(() => vi.useRealTimers());

describe("Toasts", () => {
  it("is a region named Notifications, empty at first", () => {
    render(<ToastRegion />);
    const region = screen.getByRole("region", { name: "Notifications" });
    expect(region.children.length).toBe(0);
  });

  it("shows a note as a status and an error as an alert", () => {
    render(<ToastRegion />);
    act(() => {
      toast({ text: "Saved." });
      toast({ kind: "error", text: "The Executive does not answer." });
    });
    expect(screen.getByRole("status").textContent).toContain("Saved.");
    expect(screen.getByRole("alert").textContent).toContain("The Executive does not answer.");
  });

  it("removes a note after 5 s and keeps an error", () => {
    vi.useFakeTimers();
    render(<ToastRegion />);
    act(() => {
      toast({ text: "Saved." });
      toast({ kind: "error", text: "Failed." });
    });
    act(() => vi.advanceTimersByTime(4999));
    expect(screen.queryByText("Saved.")).not.toBeNull();
    act(() => vi.advanceTimersByTime(2));
    expect(screen.queryByText("Saved.")).toBeNull();
    act(() => vi.advanceTimersByTime(60000));
    expect(screen.queryByText("Failed.")).not.toBeNull();
  });

  it("dismisses one toast with its button", () => {
    render(<ToastRegion />);
    act(() => {
      toast({ kind: "error", text: "First." });
      toast({ kind: "error", text: "Second." });
    });
    fireEvent.click(screen.getAllByRole("button", { name: "Dismiss" })[0]);
    expect(screen.queryByText("First.")).toBeNull();
    expect(screen.queryByText("Second.")).not.toBeNull();
  });

  it("keeps only the last four", () => {
    render(<ToastRegion />);
    act(() => {
      for (let i = 1; i <= 6; i += 1) toast({ kind: "error", text: `Error ${i}` });
    });
    expect(screen.queryByText("Error 2")).toBeNull();
    expect(screen.queryByText("Error 3")).not.toBeNull();
    expect(screen.queryByText("Error 6")).not.toBeNull();
    expect(screen.getAllByRole("alert").length).toBe(4);
  });

  it("clearToasts empties the region and leaves no timer", () => {
    vi.useFakeTimers();
    render(<ToastRegion />);
    act(() => toast({ text: "Saved." }));
    expect(vi.getTimerCount()).toBe(1);
    act(() => clearToasts());
    expect(screen.queryByText("Saved.")).toBeNull();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("draws text as text, never as markup", () => {
    render(<ToastRegion />);
    act(() => toast({ text: "<b>bold</b>" }));
    expect(screen.getByText("<b>bold</b>")).toBeTruthy();
  });
});
