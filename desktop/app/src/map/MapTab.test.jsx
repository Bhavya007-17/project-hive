// @vitest-environment jsdom
// Tests the Map tab as a whole: its states, choosing a thing in the list and on the map, and asking for a view.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { getStore, setSlices } from "../api/store.js";
import { emptyWorld } from "../api/worldState.js";
import { parseRoute } from "../shell/route.js";
import { fleetStatus, missionStateAt } from "../testing/fixtures.js";
import MapTab from "./MapTab.jsx";

vi.mock("../live/WhyDialog.jsx", () => ({ WhyDialog: ({ missionId }) => <p>{`Pictures of ${missionId}`}</p> }));
vi.mock("../api/world.js", async () => {
  const { useSlice } = await import("../api/store.js");
  return { useWorld: () => useSlice("world") };
});

const setConn = (patch) => setSlices({ conn: { ...getStore().conn, ...patch } });
const up = { up: true, since: 1 };
const at = (x_m, y_m) => ({ value: { x_m, y_m }, state: "observed", capturedAt: 10, seenBy: ["rover-01"], observationId: "o1" });
const thing = (name, facts) => ({ name, facts, relations: {} });
const world = {
  ...emptyWorld,
  session: "m12.s1",
  robots: { "rover-01": thing("rover-01", { pose: at(0, 0) }) },
  objects: { box_17: thing("box_17", { pose: at(2, 0) }) },
  sightings: { "box_groups:1": thing("box_groups:1", { pose: at(1, 1) }) },
};

let drawn;

/* The viewer is not installed. The tab must work without it. */
async function show(props = {}) {
  const view = render(<MapTab {...props} />);
  await screen.findByText("The 3D viewer is not installed on this computer");
  return view;
}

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
  vi.stubGlobal("fetch", async () => new Response("", { status: 404 }));
  setConn({ door2: up, exec: up });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.location.hash = "";
});

describe("states", () => {
  it("says that the map starts with a mission", async () => {
    await show();
    expect(screen.getByText("The map starts with a mission")).toBeTruthy();
  });

  it("says that nothing has been seen yet", async () => {
    setSlices({ mission: missionStateAt(33) });
    await show();
    expect(screen.getByText("Nothing has been seen yet")).toBeTruthy();
  });

  it("does not claim that there is no mission while the Executive is silent", async () => {
    setConn({ exec: { up: false, since: 1 } });
    await show();
    expect(screen.queryByText("The map starts with a mission")).toBeNull();
  });

  it("says that it is still connecting", async () => {
    setConn({ door2: { up: null, since: null } });
    await show();
    expect(screen.getByText("Connecting to the live map feed")).toBeTruthy();
  });

  it("keeps the last picture, faded, when the feed is down", async () => {
    setConn({ door2: { up: false, since: 1 } });
    setSlices({ world });
    await show();
    expect(screen.getByText("The live map feed does not answer.")).toBeTruthy();
    expect(screen.getByText("box_17").closest(".opacity-50")).toBeTruthy();
    expect(screen.getByRole("img").closest(".opacity-50")).toBeTruthy();
  });

  it("tags a simulated run", async () => {
    setSlices({ fleet: fleetStatus({ "rover-01": { clock: "sim" } }) });
    await show();
    expect(screen.getByText("SIM")).toBeTruthy();
  });
});

describe("choosing", () => {
  beforeEach(() => setSlices({ world, mission: missionStateAt(77) }));

  it("puts a thing of the list into the address", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: /^box_17/ }));
    expect(parseRoute(window.location.hash)).toEqual({ tab: "map", parts: ["box_17"] });
  });

  it("picks a thing on the map with a click, and nothing after a drag", async () => {
    await show();
    // 320 by 320 px at 64 px per metre, around x 1 m, y 0.5 m: box_17 stands 64 px right of the middle and 32 px below it.
    const map = screen.getByRole("img");
    fireEvent.pointerDown(map, { clientX: 224, clientY: 192 });
    fireEvent.pointerMove(map, { clientX: 260, clientY: 192 });
    fireEvent.pointerUp(map, { clientX: 260, clientY: 192 });
    expect(window.location.hash).toBe("");
    fireEvent.click(screen.getByRole("button", { name: "Show all" }));
    fireEvent.pointerDown(map, { clientX: 224, clientY: 192 });
    fireEvent.pointerUp(map, { clientX: 224, clientY: 192 });
    expect(window.location.hash).toBe("#/map/box_17");
  });

  it("zooms with the buttons and goes back to everything", async () => {
    await show();
    const place = () => drawn.filter(([name, words]) => name === "fillText" && words === "box_17").at(-1).slice(2);
    const before = place();
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(place()[0]).toBeGreaterThan(before[0]);
    fireEvent.click(screen.getByRole("button", { name: "Show all" }));
    expect(place()).toEqual(before);
    fireEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(place()[0]).toBeLessThan(before[0]);
  });

  it("keeps the view while things move inside it and widens it when one leaves", async () => {
    await show();
    const place = () => drawn.filter(([name, words]) => name === "fillText" && words === "box_17").at(-1).slice(2);
    const before = place();
    const rover = (x) => act(() => setSlices({ world: { ...world, robots: { "rover-01": thing("rover-01", { pose: at(x, 0) }) } } }));
    rover(1);
    expect(place()).toEqual(before);
    rover(9);
    expect(place()).not.toEqual(before);
  });

  it("shows the card of the chosen thing and opens the request for a view", async () => {
    await show({ chosen: "box_17" });
    expect(screen.getByRole("heading", { name: "box_17" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Ask for a view" }));
    expect(screen.getByRole("dialog", { name: "Ask for a view of box_17" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("takes the picture behind a fact from the mission of the map, not from a newer one", async () => {
    setSlices({ world: { ...world, session: "m11.s1" } });
    await show({ chosen: "box_17" });
    fireEvent.click(screen.getByRole("button", { name: "Why? Pose" }));
    expect(screen.getByText("Pictures of m11")).toBeTruthy();
  });

  it("offers no view of a sighting without a name", async () => {
    await show({ chosen: "box_groups:1" });
    expect(screen.getByRole("heading", { name: "box_groups:1" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Ask for a view" })).toBeNull();
  });

  it("says when the chosen thing is not there", async () => {
    await show({ chosen: "box_99" });
    expect(screen.getByText("box_99 is not on the map")).toBeTruthy();
  });
});
