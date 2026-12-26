// @vitest-environment jsdom
// Tests the drift card: what changed, what is paused, and the way to add the robot again.
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { means } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import { DriftCard } from "./DriftCard.jsx";

const drift = example("onboarding", "drift_report--new-code");

describe("DriftCard", () => {
  it("shows both sides of the change with short hashes, and the paused skills", () => {
    render(<DriftCard drift={drift} />);
    expect(screen.getByText("config/arm.yaml")).toBeTruthy();
    expect(screen.getByText("ddf7ff5ebd9d")).toBeTruthy();
    expect(screen.getByText("69ced9de1ed5")).toBeTruthy();
    expect(screen.getByText("Paused until it is added again: Pick, Place.")).toBeTruthy();
    expect(screen.getByText("No longer sure: arm.joint1.velocity_limit.")).toBeTruthy();
  });

  it("shows plain values as they are, and how the live graph differs", () => {
    const change = { kind: "live_differs", what: "/cmd_vel", difference: "extra", approved: "1 sender", now: "2 senders" };
    render(<DriftCard drift={{ ...drift, changes: [change], paused: [], stale_facts: [] }} />);
    expect(screen.getByText("1 sender")).toBeTruthy();
    expect(screen.getByText("2 senders")).toBeTruthy();
    expect(screen.getByText(`${means("onboarding:drift_kind", "live_differs")} There, but not expected.`)).toBeTruthy();
    expect(screen.queryByText(/Paused until/)).toBeNull();
  });

  it("opens the form with the robot filled in", () => {
    render(<DriftCard drift={drift} />);
    fireEvent.click(screen.getByRole("button", { name: "Add rover-01 again" }));
    expect(window.location.hash).toBe("#/composer/add/rover-01");
  });

  it("shows nothing without a report", () => {
    const { container } = render(<DriftCard drift={null} />);
    expect(container.innerHTML).toBe("");
  });
});
