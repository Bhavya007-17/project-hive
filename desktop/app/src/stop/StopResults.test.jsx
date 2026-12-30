// @vitest-environment jsdom
// The list of a stop: one line per robot, and open until the person closes it.
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { clock } from "../ui/text.js";
import { StopResults } from "./StopResults.jsx";

const run = {
  stopId: "stop-1",
  at: 1798113600,
  title: "STOP ALL",
  lines: [
    { robotId: "rover-01", state: "confirmed", text: "stopped (confirmed)", tone: "live" },
    { robotId: "mule-01", state: "no_answer", text: "no answer, still sending. Use the physical stop.", tone: "danger" },
  ],
};

test("shows one line per robot, the time, and that this is no emergency stop", () => {
  render(<StopResults onClose={() => {}} run={run} />);
  const list = screen.getByRole("status", { name: "STOP ALL results" });
  expect(list.textContent).toContain(`Software stop, not an emergency stop. Pressed at ${clock(run.at)}.`);
  expect(screen.getByTestId("stop-line-rover-01").textContent).toBe("rover-01stopped (confirmed)");
  const mule = screen.getByTestId("stop-line-mule-01");
  expect(mule.textContent).toContain("Use the physical stop.");
  expect(mule.querySelector(".text-danger")).toBeTruthy();
});

test("only the person closes it, not the Escape key", () => {
  const onClose = vi.fn();
  render(<StopResults onClose={onClose} run={run} />);
  fireEvent.keyDown(document.body, { key: "Escape" });
  expect(onClose).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Close STOP ALL results" }));
  expect(onClose).toHaveBeenCalledTimes(1);
});
