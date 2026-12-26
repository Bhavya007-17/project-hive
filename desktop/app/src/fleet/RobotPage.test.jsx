// @vitest-environment jsdom
// Tests the page of one robot with the real store and drive panel: its parts, refusals, missing package, silent services.
import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { RequestError } from "../api/request.js";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { noteServerTime } from "../api/time.js";
import { example, fleetStatus } from "../testing/fixtures.js";
import { clearRefusals, noteRefusal } from "./fleetModel.js";
import { RobotPage } from "./RobotPage.jsx";

const world = vi.hoisted(() => ({ pkg: null }));
vi.mock("../api/packages.js", () => ({ usePackage: () => world.pkg }));
vi.mock("../api/world.js", () => ({ useChannels: () => [], useChannel: () => null }));
vi.mock("../api/camera.js", () => ({ useCamera: () => ({ offered: false, url: null, at: null }) }));

const loaded = (id) => ({ data: example("package", `package--${id}`), error: null, loading: false });
const none = (change = {}) => ({ data: null, error: null, loading: false, ...change });
const service = (name, up) => act(() => setSlices({ conn: { ...getStore().conn, [name]: { up, since: 100 } } }));
const draw = (id) => act(async () => render(<RobotPage robotId={id} />));
const heading = (name) => screen.queryByRole("heading", { name });

beforeEach(() => {
  vi.stubGlobal("fetch", async () => ({ ok: true, status: 200, text: async () => JSON.stringify(example("gateway", "flight_settings--read")) }));
  setName("Sam");
  world.pkg = loaded("rover-01");
  const fleet = fleetStatus();
  noteServerTime(fleet.sent_at);
  setSlices({ fleet, robots: [example("onboarding", "robot_record--rover-live")] });
  service("fleet", true);
  service("composer", true);
});
afterEach(() => {
  clearRefusals();
  vi.unstubAllGlobals();
});

describe("RobotPage", () => {
  it("shows the values, the drive buttons, the topics and the way to the Composer", async () => {
    await draw("rover-01");
    expect(heading("rover-01")).toBeTruthy();
    expect(screen.getByText("Stopped: Gateway start")).toBeTruthy();
    expect(screen.getByText("Cause of the stop")).toBeTruthy();
    expect(heading("Drive rover-01 by hand")).toBeTruthy();
    expect(screen.getByText("/rover_01/unilidar/cloud")).toBeTruthy();
    expect(screen.getByText("Pick is paused.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open in the Composer tab" }).getAttribute("href")).toBe("#/composer/robot/rover-01");
    expect(screen.getByRole("button", { name: "Re-arm" }).disabled).toBe(false);
    expect(heading("Safety settings of the drone")).toBeNull();
  });

  it("the drone also shows its safety settings", async () => {
    world.pkg = loaded("drone-01");
    await draw("drone-01");
    expect(heading("Safety settings of the drone")).toBeTruthy();
    expect(screen.getByRole("rowheader", { name: "NAV_RCL_ACT" })).toBeTruthy();
  });

  it("lists what the gateway refused, for this robot only", async () => {
    await draw("rover-01");
    const refused = (words) => new RequestError({ kind: "refused", status: 409, service: "rover-01", code: "over_cap", words });
    act(() => noteRefusal("rover-01", refused("The step is longer than the cap.")));
    act(() => noteRefusal("mule-01", refused("Not here.")));
    expect(screen.getByText("The step is longer than the cap.")).toBeTruthy();
    expect(screen.getByText("over_cap")).toBeTruthy();
    expect(screen.queryByText("Not here.")).toBeNull();
  });

  it("tells a silent Composer from a robot without a package and from one that still loads", async () => {
    world.pkg = none({ loading: true });
    await draw("rover-01");
    expect(screen.getByText("Loading the topics of this robot.")).toBeTruthy();
    world.pkg = none();
    service("composer", null);
    expect(screen.getByText("The Composer has no package of this robot.")).toBeTruthy();
    service("composer", false);
    expect(screen.getByText("The Composer does not answer.")).toBeTruthy();
  });

  it("a Composer that falls silent is named, and the topics that were loaded stay", async () => {
    await draw("rover-01");
    expect(screen.queryByText("The Composer does not answer.")).toBeNull();
    service("composer", false);
    expect(screen.getByText("The Composer does not answer.")).toBeTruthy();
    expect(screen.getByText("/rover_01/unilidar/cloud")).toBeTruthy();
  });

  it("with old values it says so and does not re-arm, but the stop button works", async () => {
    await draw("rover-01");
    service("fleet", false);
    expect(screen.getByText(/The values are old\. Last heard/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Re-arm" }).disabled).toBe(true);
    expect(screen.getByRole("button", { name: "Stop this robot" }).disabled).toBe(false);
    expect(screen.getByText("23.9 V")).toBeTruthy();
  });

  it("before any value came the robot can be stopped", async () => {
    act(() => setSlices({ fleet: null }));
    service("fleet", false);
    await draw("rover-01");
    expect(screen.getByText("No value has arrived yet.")).toBeTruthy();
    expect(screen.getByText("The fleet service does not answer.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Stop this robot" })).toBeTruthy();
  });

  it("a robot that is not in the fleet has no buttons", async () => {
    await draw("rover-09");
    expect(screen.getByText("This robot is not in the fleet")).toBeTruthy();
    expect(screen.queryAllByRole("button")).toEqual([]);
    expect(screen.getByRole("link", { name: "All robots" }).getAttribute("href")).toBe("#/fleet");
  });
});
