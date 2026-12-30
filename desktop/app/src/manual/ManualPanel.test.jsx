// @vitest-environment jsdom
// Tests the drive panel with the real store, hold and buttons: driving, the held values, refusals, the camera, and small screens.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RequestError } from "../api/request.js";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { example, fleetStatus } from "../testing/fixtures.js";
import { ManualPanel } from "./ManualPanel.jsx";

const world = vi.hoisted(() => ({ bodies: [], answer: null, packages: {}, topics: [] }));

vi.mock("../api/gateway.js", () => ({
  postHold: async (robotId, body) => {
    world.bodies.push([robotId, body.button, body.pressed]);
    return world.answer ? world.answer(body) : { accepted: true };
  },
  beaconHold: () => true,
  handBack: async () => ({ accepted: true }),
}));
vi.mock("../stop/useStop.js", () => ({ onStop: () => () => {} }));
vi.mock("../fleet/fleetModel.js", () => ({ noteRefusal: () => {} }));
vi.mock("../api/packages.js", () => ({ usePackage: (robotId) => world.packages[robotId] }));
vi.mock("../api/camera.js", () => ({
  useCamera: (topic) => {
    world.topics.push(topic);
    return { offered: false, url: null, at: null };
  },
}));

function loaded(robotId) {
  const data = example("package", `package--${robotId}`);
  for (const control of data.remote_control.controls) control.passed = true;
  return { data, error: null, loading: false };
}
const labelOf = (robotId, id) => world.packages[robotId].data.remote_control.controls.find((c) => c.id === id).label;
const forward = (robotId = "rover-01") => screen.getByRole("button", { name: labelOf(robotId, "drive_forward") });
const down = (element) => fireEvent.pointerDown(element, { button: 0, buttons: 1, pointerId: 1, isPrimary: true });
const up = () => fireEvent.pointerUp(document.body, { pointerId: 1 });
const later = (ms) => act(() => vi.advanceTimersByTimeAsync(ms));
const setFleet = (change = {}) =>
  act(() => setSlices({ fleet: fleetStatus({ "rover-01": { stop: "none" }, "mule-01": { stop: "none" }, ...change }) }));
const setService = (name, up_) => act(() => setSlices({ conn: { ...getStore().conn, [name]: { up: up_, since: 100 } } }));

beforeEach(() => {
  vi.useFakeTimers();
  Object.assign(world, { bodies: [], answer: null, topics: [] });
  world.packages = { "rover-01": loaded("rover-01"), "mule-01": loaded("mule-01"), "drone-01": loaded("drone-01") };
  setName("Sam");
  setFleet();
});
afterEach(() => {
  delete window.matchMedia;
});

describe("driving", () => {
  it("moves the robot only while the button is held, and shows the fixed speed", async () => {
    render(<ManualPanel robotId="rover-01" />);
    expect(screen.getByRole("heading", { name: "Drive rover-01 by hand" })).toBeTruthy();
    expect(screen.getByText("Only at the desktop screen, with the robot in sight.")).toBeTruthy();
    expect(screen.queryByRole("slider")).toBeNull();
    expect(screen.getByText("No button is held.")).toBeTruthy();
    down(forward());
    await later(260);
    expect(screen.getByText(/^Held:/).textContent).toMatch(/\d m\/s$/);
    up();
    await later(1000);
    expect(world.bodies).toEqual([
      ["rover-01", "drive_forward", true],
      ["rover-01", "drive_forward", true],
      ["rover-01", "drive_forward", false],
    ]);
    expect(screen.getByText("No button is held.")).toBeTruthy();
  });

  it("ends the hold when the panel changes to another robot", async () => {
    const { rerender } = render(<ManualPanel robotId="rover-01" />);
    down(forward());
    await later(1);
    rerender(<ManualPanel robotId="mule-01" />);
    await later(1000);
    expect(world.bodies).toEqual([
      ["rover-01", "drive_forward", true],
      ["rover-01", "drive_forward", false],
    ]);
    expect(forward("mule-01").getAttribute("aria-pressed")).toBe("false");
  });

  it("ends the hold when the fleet status reports a stop", async () => {
    render(<ManualPanel robotId="rover-01" />);
    fireEvent.keyDown(document.body, { key: "w" });
    await later(1);
    expect(world.bodies).toEqual([["rover-01", "drive_forward", true]]);
    setFleet({ "rover-01": { stop: "confirmed" } });
    await later(1000);
    expect(world.bodies.at(-1)).toEqual(["rover-01", "drive_forward", false]);
    expect(world.bodies).toHaveLength(2);
    expect(screen.getByText("Stopped. Re-arm it first.")).toBeTruthy();
  });

  it("shows the words of a refusal under the pad, and not for another robot", async () => {
    world.answer = (body) =>
      body.pressed
        ? Promise.reject(new RequestError({ kind: "refused", status: 409, service: "rover-01", code: "someone_else", words: "Kim drives this robot." }))
        : Promise.resolve({});
    const { rerender } = render(<ManualPanel robotId="rover-01" />);
    down(forward());
    await later(1);
    expect(screen.getByRole("alert").textContent).toContain("Kim drives this robot.");
    up();
    expect(screen.getByRole("alert")).toBeTruthy();
    rerender(<ManualPanel robotId="mule-01" />);
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("what the robot reports", () => {
  it("shows the mode, who set it and the stop, and says what is not reported", () => {
    render(<ManualPanel robotId="rover-01" />);
    expect(screen.getByText("Mode").nextSibling.textContent).toMatch(/agent/i);
    expect(screen.getByText("Set by").nextSibling.textContent).toBe("not reported");
    expect(screen.getByText("Stop")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Hand back to the agent" }).disabled).toBe(true);
  });

  it("the fleet service is down: it is said, and the buttons stay, because the gateway decides", () => {
    render(<ManualPanel robotId="rover-01" />);
    setService("fleet", false);
    expect(screen.getByText("The fleet service does not answer.")).toBeTruthy();
    expect(forward().disabled).toBe(false);
  });
});

describe("the package", () => {
  it("loads", () => {
    world.packages["rover-01"] = { data: null, error: null, loading: true };
    render(<ManualPanel robotId="rover-01" />);
    expect(screen.getByText("Loading the buttons of this robot")).toBeTruthy();
  });

  it("the Composer does not answer", () => {
    const error = new RequestError({ kind: "down", service: "composer", words: "The Composer does not answer." });
    world.packages["rover-01"] = { data: null, error, loading: false };
    render(<ManualPanel robotId="rover-01" />);
    expect(screen.getByText("The Composer does not answer.")).toBeTruthy();
    expect(screen.getByText("The robot's button list is not loaded.")).toBeTruthy();
  });

  it("a package without a button list says so and does not blank the panel", () => {
    delete world.packages["rover-01"].data.remote_control;
    render(<ManualPanel robotId="rover-01" />);
    expect(screen.getByText("This robot has no buttons for driving by hand.")).toBeTruthy();
    expect(screen.getByText("No button is held.")).toBeTruthy();
  });

  it("a held button without a list of values is still named", async () => {
    delete world.packages["rover-01"].data.remote_control.controls.find((c) => c.id === "drive_forward").values;
    render(<ManualPanel robotId="rover-01" />);
    down(forward());
    await later(1);
    expect(screen.getByText(/^Held:/).textContent).toBe(`Held: ${labelOf("rover-01", "drive_forward")}`);
    up();
  });

  it("the Composer refuses", () => {
    const error = new RequestError({ kind: "refused", status: 404, service: "composer", code: "no_robot", words: "No such robot." });
    world.packages["rover-01"] = { data: null, error, loading: false };
    render(<ManualPanel robotId="rover-01" />);
    expect(screen.getByRole("alert").textContent).toContain("No such robot.");
  });
});

describe("the camera", () => {
  it("one camera is shown without a choice, and the buttons work without its picture", () => {
    render(<ManualPanel robotId="rover-01" />);
    expect(new Set(world.topics)).toEqual(new Set(["/rover_01/wrist/image_raw/compressed"]));
    expect(screen.queryByRole("group", { name: "Camera" })).toBeNull();
    setService("door2", false);
    expect(screen.getByText("The live map feed does not answer.")).toBeTruthy();
    expect(forward().disabled).toBe(false);
  });

  it("the drone has two cameras to choose from", () => {
    render(<ManualPanel robotId="drone-01" />);
    expect(world.topics.at(-1)).toBe("/drone_01/front/color/image_raw/compressed");
    const choice = within(screen.getByRole("group", { name: "Camera" })).getAllByRole("button");
    expect(choice.map((b) => b.textContent)).toEqual(["color", "down color"]);
    fireEvent.click(screen.getByRole("button", { name: "down color" }));
    expect(world.topics.at(-1)).toBe("/drone_01/down/image_raw/compressed");
    expect(screen.getByRole("button", { name: "down color" }).getAttribute("aria-pressed")).toBe("true");
  });

  it("the mule has none", () => {
    render(<ManualPanel robotId="mule-01" />);
    expect(screen.getByText("This robot has no camera.")).toBeTruthy();
  });
});

describe("a small screen", () => {
  function screenOf(narrow) {
    const query = { matches: narrow, listeners: new Set() };
    query.addEventListener = (_, fn) => query.listeners.add(fn);
    query.removeEventListener = (_, fn) => query.listeners.delete(fn);
    window.matchMedia = () => query;
    return query;
  }

  it("has no buttons, and no key drives either", async () => {
    screenOf(true);
    render(<ManualPanel robotId="rover-01" />);
    expect(screen.getByText("Driving works only at the desktop screen.")).toBeTruthy();
    expect(screen.queryByRole("group", { name: "Drive" })).toBeNull();
    fireEvent.keyDown(document.body, { key: "w" });
    await later(300);
    expect(world.bodies).toEqual([]);
  });

  it("ends a hold when the window becomes that small", async () => {
    const query = screenOf(false);
    render(<ManualPanel robotId="rover-01" />);
    down(forward());
    await later(1);
    query.matches = true;
    act(() => query.listeners.forEach((fn) => fn()));
    await later(1000);
    expect(world.bodies).toEqual([
      ["rover-01", "drive_forward", true],
      ["rover-01", "drive_forward", false],
    ]);
  });
});
