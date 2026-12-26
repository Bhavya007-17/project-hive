// @vitest-environment jsdom
// Tests the Fleet tab in each state: before the first answer, service down, no robots, live, silent, and the page of one robot.
import { act, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { noteServerTime } from "../api/time.js";
import { example, fleetStatus, missionStateAt } from "../testing/fixtures.js";
import FleetTab from "./FleetTab.jsx";

vi.mock("./RobotPage.jsx", async (original) => ({ ...(await original()), RobotPage: ({ robotId }) => <p>Page of {robotId}</p> }));
vi.mock("../api/world.js", () => ({ useChannels: () => [], useChannel: () => null }));

const service = (up) => act(() => setSlices({ conn: { ...getStore().conn, fleet: { up, since: 100 } } }));
const arrive = (fleet) => {
  noteServerTime(fleet.sent_at);
  act(() => setSlices({ fleet }));
};
const card = (id) => within(screen.getByRole("article", { name: id }));

beforeEach(() => {
  vi.useFakeTimers();
  setName("Sam");
});

describe("before the first status", () => {
  it("waits without a claim about any robot", () => {
    render(<FleetTab />);
    expect(screen.getByRole("status").textContent).toBe("Waiting for the fleet service");
    expect(screen.queryByRole("article")).toBeNull();
    expect(screen.queryByText(/does not answer/)).toBeNull();
  });

  it("with the service down every robot can still be stopped", () => {
    service(false);
    render(<FleetTab />);
    expect(screen.getByText("The fleet service does not answer.")).toBeTruthy();
    expect(screen.getByText("STOP ALL and Stop this robot still work.")).toBeTruthy();
    expect(screen.getAllByRole("button", { name: "Stop this robot" }).map((b) => b.title)).toEqual([
      "Stop rover-01",
      "Stop mule-01",
      "Stop drone-01",
    ]);
  });
});

describe("with a status", () => {
  it("shows one card for each robot, with its own state, record and question", () => {
    service(true);
    arrive(fleetStatus({ "rover-01": { stop: "none" } }));
    const hand_up = example("executive", "hand_up--two-boxes");
    act(() =>
      setSlices({
        robots: [example("onboarding", "robot_record--rover-live")],
        mission: { ...missionStateAt(77), hand_ups: [{ attempt_id: "m1.r1.t1.a1", robot_id: "drone-01", hand_up }] },
      }),
    );
    render(<FleetTab />);
    expect(screen.getByRole("heading", { name: "Your fleet" })).toBeTruthy();
    expect(screen.getByText("3 robots, 2 stopped")).toBeTruthy();
    expect(card("rover-01").getByText("Agent")).toBeTruthy();
    expect(card("rover-01").getByText("Pick is paused.")).toBeTruthy();
    expect(card("mule-01").getByText("Paused skills: not reported")).toBeTruthy();
    expect(card("mule-01").getByRole("button", { name: "Re-arm" }).disabled).toBe(true);
    expect(card("drone-01").getByText("Asks something").title).toBe(hand_up.words);
    expect(card("rover-01").queryByText("Asks something")).toBeNull();
  });

  it("no robot: it says what to do first", () => {
    service(true);
    arrive({ ...fleetStatus(), robots: [] });
    render(<FleetTab />);
    expect(screen.getByText("No robot is approved yet")).toBeTruthy();
    expect(screen.getByRole("link").getAttribute("href")).toBe("#/composer");
  });

  it("a service that falls silent: the values stay, marked as old, and re-arm is off", () => {
    service(true);
    arrive(fleetStatus());
    render(<FleetTab />);
    expect(card("rover-01").getByRole("button", { name: "Re-arm" }).disabled).toBe(false);
    act(() => vi.advanceTimersByTime(12_000));
    expect(screen.getByText("The values are old. Last heard 12 s ago.")).toBeTruthy();
    expect(card("rover-01").getByText("23.9 V")).toBeTruthy();
    expect(card("rover-01").getByRole("button", { name: "Re-arm" }).disabled).toBe(true);
    expect(card("rover-01").getByRole("button", { name: "Stop this robot" }).disabled).toBe(false);
    service(false);
    expect(screen.getByText("The fleet service does not answer.")).toBeTruthy();
    expect(screen.getAllByRole("article")).toHaveLength(3);
  });

  it("a silent Composer is named, because the paused skills on the cards come from it", () => {
    service(true);
    arrive(fleetStatus());
    act(() =>
      setSlices({
        robots: [example("onboarding", "robot_record--rover-live")],
        conn: { ...getStore().conn, composer: { up: false, since: 100 } },
      }),
    );
    render(<FleetTab />);
    expect(screen.getByText("The Composer does not answer.")).toBeTruthy();
    expect(card("rover-01").getByText("Pick is paused.")).toBeTruthy();
  });

  it("leaves no timer behind", () => {
    service(true);
    arrive(fleetStatus());
    vi.advanceTimersByTime(0);
    expect(vi.getTimerCount()).toBe(0);
    render(<FleetTab />).unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});

it("an address with a robot opens the page of that robot", () => {
  render(<FleetTab robotId="mule-01" />);
  expect(screen.getByText("Page of mule-01")).toBeTruthy();
});
