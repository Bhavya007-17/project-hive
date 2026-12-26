// The words of the header: services, the mission pill and the right to move.
import { expect, test } from "vitest";
import { example, logEvents, missionStateAt } from "../testing/fixtures.js";
import { liveStatus, missionClock, missionPill, movingRobot } from "./status.js";

const conn = (exec, fleet) => ({
  exec: { up: exec, since: 0 },
  fleet: { up: fleet, since: 0 },
  composer: { up: false, since: 0 },
  door2: { up: false, since: 0 },
});

test("live means that the Executive and the fleet service both answer", () => {
  expect(liveStatus(conn(true, true), false)).toMatchObject({ ok: true, down: [] });
  // The SIM tag comes from any one robot, so the words must not say that all of them are simulated.
  expect(liveStatus(conn(true, true), true).text).toBe("The Executive and the fleet service answer. At least one robot is simulated.");
});

test("what is down is named, with what still works", () => {
  const live = liveStatus(conn(false, true), false);
  expect(live.ok).toBe(false);
  expect(live.down.map((line) => line.service)).toEqual(["exec"]);
  expect(live.text).toBe("The Executive does not answer. STOP ALL and the Fleet tab still work. The mission cannot be changed.");
  expect(liveStatus(conn(false, false), false).down).toHaveLength(2);
});

test("a first try is not called down", () => {
  const live = liveStatus(conn(null, null), false);
  expect(live.ok).toBe(false);
  expect(live.text).toBe("The Executive: connecting. The fleet service: connecting.");
});

test("the pill says number, state and time", () => {
  const mission = missionStateAt(77);
  expect(missionPill(mission, 1000, 1842)).toBe("m12, Executing, 14 min 2 s");
  expect(missionPill(mission, undefined, 1842)).toBe("m12, Executing");
  expect(missionPill(mission, 1000, 999.5)).toBe("m12, Executing, 0 s");
});

test("without a mission there is no pill", () => {
  expect(missionPill(null, 1000, 1842)).toBeNull();
  expect(missionPill(missionStateAt(1), 1000, 1842)).toBeNull();
});

test("the clock runs from the first event, and stands still after the end", () => {
  const log = logEvents();
  const created = log.find((row) => row.event === "mission_created").at;
  const ended = log.find((row) => row.event === "ended").at;
  expect(missionClock(missionStateAt(77), log, 5)).toEqual({ startedAt: created, now: 5 });
  expect(missionClock(missionStateAt(333), log, 5)).toEqual({ startedAt: created, now: ended });
  expect(missionClock(missionStateAt(77), [], 5)).toEqual({ startedAt: undefined, now: 5 });
});

test("the right to move is the motion grant, not the deck", () => {
  expect(movingRobot(example("executive", "mission_state--gripping"))).toBe("rover-01");
  expect(movingRobot({ grants: [{ grant_id: "mule_deck-1", resource: "mule_deck", holder: "x", robot_id: "rover-01" }] })).toBeNull();
  expect(movingRobot(null)).toBeNull();
});
