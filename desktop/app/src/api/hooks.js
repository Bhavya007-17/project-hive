// Small hooks that give a screen the slices it needs, with the connection state of the service behind them.
import { useSlice } from "./store.js";

export function useMission() {
  const state = useSlice("mission");
  const log = useSlice("log");
  const plans = useSlice("plans");
  const conn = useSlice("conn").exec;
  return { state, log, plans, conn };
}

export function useFleet() {
  const status = useSlice("fleet");
  const conn = useSlice("conn").fleet;
  return { status, conn };
}

export function useRobotStatus(robotId) {
  const fleet = useSlice("fleet");
  return fleet?.robots?.find((robot) => robot.robot_id === robotId) ?? null;
}

export function useRobots() {
  const robots = useSlice("robots");
  const conn = useSlice("conn").composer;
  return { robots, conn };
}

export function useRuns() {
  const runs = useSlice("runs");
  const results = useSlice("results");
  const conn = useSlice("conn").composer;
  return { runs, results, conn };
}

export function useSim() {
  const fleet = useSlice("fleet");
  return Boolean(fleet?.robots?.some((robot) => robot.clock?.value === "sim"));
}
