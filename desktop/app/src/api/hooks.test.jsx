// @vitest-environment jsdom
// Tests the hooks over the store with real fleet and mission examples.
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { fleetStatus, missionStateAt } from "../testing/fixtures.js";
import { useFleet, useMission, useRobotStatus, useRobots, useRuns, useSim } from "./hooks.js";
import { setSlices } from "./store.js";

const conn = (patch) => ({
  exec: { up: null, since: null },
  fleet: { up: null, since: null },
  composer: { up: null, since: null },
  door2: { up: null, since: null },
  ...patch,
});

describe("useMission", () => {
  it("gives state, log, plans and the connection of the Executive", () => {
    const state = missionStateAt(31);
    const { result } = renderHook(() => useMission());
    expect(result.current).toEqual({ state: null, log: [], plans: [], conn: { up: null, since: null } });
    act(() => setSlices({ mission: state, conn: conn({ exec: { up: true, since: 5 } }) }));
    expect(result.current.state).toBe(state);
    expect(result.current.conn).toEqual({ up: true, since: 5 });
  });
});

describe("useFleet and useRobotStatus", () => {
  it("find the status and one robot", () => {
    const status = fleetStatus();
    const { result } = renderHook(() => ({ fleet: useFleet(), rover: useRobotStatus("rover-01"), none: useRobotStatus("rover-99") }));
    expect(result.current.fleet.status).toBeNull();
    expect(result.current.rover).toBeNull();
    act(() => setSlices({ fleet: status }));
    expect(result.current.fleet.status).toBe(status);
    expect(result.current.rover.robot_id).toBe("rover-01");
    expect(result.current.none).toBeNull();
  });
});

describe("useRobots and useRuns", () => {
  it("give the lists with the Composer connection", () => {
    const { result } = renderHook(() => ({ robots: useRobots(), runs: useRuns() }));
    expect(result.current.robots.robots).toBeNull();
    expect(result.current.runs.results).toEqual({});
    const robots = [{ robot_id: "rover-01" }];
    const runs = [{ run_id: "c7" }];
    act(() => setSlices({ robots, runs, results: { c7: [] }, conn: conn({ composer: { up: false, since: 9 } }) }));
    expect(result.current.robots.robots).toBe(robots);
    expect(result.current.runs.runs).toBe(runs);
    expect(result.current.runs.results).toEqual({ c7: [] });
    expect(result.current.runs.conn).toEqual({ up: false, since: 9 });
  });
});

describe("useSim", () => {
  it("is false without a fleet status and with real clocks", () => {
    const { result } = renderHook(() => useSim());
    expect(result.current).toBe(false);
    act(() => setSlices({ fleet: fleetStatus() }));
    expect(result.current).toBe(false);
  });

  it("is true when any robot has the clock value sim", () => {
    const { result } = renderHook(() => useSim());
    act(() => setSlices({ fleet: fleetStatus({ "mule-01": { clock: "sim" } }) }));
    expect(result.current).toBe(true);
  });
});
