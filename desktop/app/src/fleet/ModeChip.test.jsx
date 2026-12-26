// @vitest-environment jsdom
// Tests that the chip shows the words, the tone and the meaning of the robot's state.
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { means } from "../api/words.js";
import { fleetStatus } from "../testing/fixtures.js";
import { ModeChip } from "./ModeChip.jsx";

const draw = (change) => render(<ModeChip status={fleetStatus({ "drone-01": change }).robots[2]} />);

describe("ModeChip", () => {
  it.each([
    [{ stop: "none" }, "Agent", "text-live", means("gateway:control_mode", "agent")],
    [{ stop: "holding", stop_cause: "stop_all" }, "Holding on the spot: Stop all", "text-warn", means("gateway:stop_state", "holding")],
    [{ stop: "not_held" }, "Not held", "text-danger", means("gateway:stop_state", "not_held")],
    [{ stop: "none", mode: "unknown" }, "Unknown", "text-warn", "The app does not know who controls the robot."],
  ])("%o", (change, text, tone, title) => {
    draw(change);
    const chip = screen.getByText(text);
    expect(chip.className).toContain(tone);
    expect(chip.title).toBe(title);
  });
});
