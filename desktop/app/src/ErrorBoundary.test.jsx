// @vitest-environment jsdom
// Tests that a crash in a child shows the stop text, and that a healthy child is left alone.
import { render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ErrorBoundary } from "./ErrorBoundary.jsx";

function Broken() {
  throw new Error("the map blew up");
}

beforeEach(() => vi.spyOn(console, "error").mockImplementation(() => {}));
afterEach(() => vi.restoreAllMocks());

it("shows the message, a Reload button and the line about the robots", () => {
  render(
    <ErrorBoundary>
      <Broken />
    </ErrorBoundary>,
  );
  expect(screen.getByRole("alert").textContent).toContain("The app stopped working");
  expect(screen.getByText("the map blew up")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Reload" })).toBeTruthy();
  expect(screen.getByText(/The robots go on\. To stop them, press the physical stop, or reload and press STOP ALL\./)).toBeTruthy();
});

it("draws its children when nothing is wrong", () => {
  render(
    <ErrorBoundary>
      <p>all well</p>
    </ErrorBoundary>,
  );
  expect(screen.getByText("all well")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});
