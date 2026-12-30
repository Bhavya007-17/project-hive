// @vitest-environment jsdom
// Tests the small map beside the mission: what it says about the feed, and that a click opens the Map tab.
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { getStore, setSlices } from "../api/store.js";
import { emptyWorld } from "../api/worldState.js";
import { MiniMap } from "./MiniMap.jsx";

vi.mock("../api/world.js", async () => {
  const { useSlice } = await import("../api/store.js");
  return { useWorld: () => useSlice("world") };
});

const door = (up) => setSlices({ conn: { ...getStore().conn, door2: { up, since: 5 } } });
const pose = { value: { x_m: 1, y_m: 1 }, state: "observed", capturedAt: 1 };
const world = { ...emptyWorld, robots: { "rover-01": { name: "rover-01", facts: { pose }, relations: {} } } };

let drawn;

beforeEach(() => {
  drawn = [];
  const draw = new Proxy({}, {
    get: (_, name) => (...args) => {
      drawn.push([name, ...args]);
      return { width: 8 * String(args[0]).length };
    },
    set: () => true,
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(draw);
  window.location.hash = "#/mission";
});

afterEach(() => {
  vi.restoreAllMocks();
  window.location.hash = "";
});

it("draws the live world and opens the Map tab", () => {
  door(true);
  setSlices({ world });
  render(<MiniMap />);
  expect(screen.getByRole("img", { name: "Map with 1 robot and 0 objects" }).style.height).toBe("220px");
  expect(drawn.some(([name, words]) => name === "fillText" && words === "rover-01")).toBe(true);
  expect(screen.queryByText("Nothing has been seen yet.")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Open the Map tab" }));
  expect(window.location.hash).toBe("#/map");
});

it("says when nothing has been seen", () => {
  door(true);
  render(<MiniMap />);
  expect(screen.getByText("Nothing has been seen yet.")).toBeTruthy();
});

it("does not say that nothing was seen before the feed has answered", () => {
  door(null);
  render(<MiniMap />);
  expect(screen.queryByText("Nothing has been seen yet.")).toBeNull();
  expect(screen.getByText("Connecting to the live map feed.")).toBeTruthy();
});

it("keeps the old picture, faded, when the feed is down", () => {
  door(false);
  setSlices({ world });
  render(<MiniMap height={180} />);
  expect(screen.getByRole("status").textContent).toBe("The live map feed does not answer.");
  const map = screen.getByRole("img", { name: "Map with 1 robot and 0 objects" });
  expect(map.closest(".opacity-50")).toBeTruthy();
});
