// @vitest-environment jsdom
// Tests the list of things: groups, words, state, who saw it last, and choosing.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { emptyWorld } from "../api/worldState.js";
import { ObjectList } from "./ObjectList.jsx";

const NOW = 1000;
const fact = (value, more = {}) => ({ value, state: "observed", observer: "rover-01", seenBy: ["rover-01"], capturedAt: NOW - 12, ...more });
const thing = (name, facts, relations = {}) => ({ name, facts, relations });

const world = {
  ...emptyWorld,
  robots: { "rover-01": thing("rover-01", { pose: fact({ x_m: 1, y_m: 2 }) }) },
  objects: {
    box_17: thing("box_17", { color: fact("red", { observer: "drone-01", seenBy: ["drone-01"] }), class: fact("box") }, {
      "on:mule-01/deck": fact("mule-01/deck", { state: "predicted", capturedAt: NOW - 5 }),
    }),
    box_2: thing("box_2", { class: fact("box", { state: null }) }),
    "mule-01/deck": thing("mule-01/deck", { pose: fact({ x_m: 1, y_m: 2 }, { state: "stale" }) }),
  },
  sightings: { "box_groups:9": thing("box_groups:9", { pose: fact({ x_m: 3, y_m: 2 }, { state: null }) }) },
};

const show = (props = {}) => render(<ObjectList now={NOW} onChoose={vi.fn()} world={world} {...props} />);
const row = (name) => screen.getByRole("button", { name: new RegExp(`^${name}`) });

it("shows each thing in its group with its words, its state and who saw it last", () => {
  show();
  expect(screen.getAllByRole("heading").map((h) => h.textContent)).toEqual(["Robots", "Objects", "Robot parts"]);
  const box = within(row("box_17"));
  expect(box.getByText("red box, on the deck of mule-01")).toBeTruthy();
  expect(box.getByText("Predicted, not seen")).toBeTruthy();
  expect(box.getByText("Worked out from what was seen by rover-01 5 s ago")).toBeTruthy();
  expect(within(row("mule-01/deck")).getByText("Stale")).toBeTruthy();
  expect(within(row("mule-01/deck")).getByText("Last seen by rover-01 12 s ago")).toBeTruthy();
});

it("says that a state is not reported", () => {
  show();
  expect(within(row("box_2")).getByText("State not reported")).toBeTruthy();
});

it("sorts by number", () => {
  show();
  const names = screen.getAllByRole("button", { name: /^box_\d/ }).map((b) => b.textContent.match(/^box_\d+?(?=[SP]|\D)/)?.[0]);
  expect(names).toEqual(["box_2", "box_17"]);
});

it("counts the sightings without a name and opens them on a click", () => {
  show();
  const fold = screen.getByRole("button", { name: /Sightings without a name yet/ });
  expect(fold.textContent).toContain("1");
  expect(screen.queryByText("box_groups:9")).toBeNull();
  fireEvent.click(fold);
  expect(screen.getByText("box_groups:9")).toBeTruthy();
});

it("chooses a thing and marks the chosen one", () => {
  const onChoose = vi.fn();
  show({ chosen: "box_17", onChoose });
  expect(row("box_17").getAttribute("aria-pressed")).toBe("true");
  expect(row("box_2").getAttribute("aria-pressed")).toBe("false");
  fireEvent.click(row("rover-01"));
  expect(onChoose).toHaveBeenCalledWith("rover-01");
});

it("fades the list when the feed is down", () => {
  const { container, rerender } = show({ stale: true });
  expect(container.firstChild.className).toContain("opacity-50");
  rerender(<ObjectList now={NOW} onChoose={() => {}} world={world} />);
  expect(container.firstChild.className).not.toContain("opacity-50");
});
