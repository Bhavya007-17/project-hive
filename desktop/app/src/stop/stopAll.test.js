// The stop runner: every gateway in the same tick, sent again until each one answers, and no "stopped" before the proof.
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { fleetStatus } from "../testing/fixtures.js";
import { CONFIRM_MS, RED_MS, RESEND_MS, startStop } from "./stopAll.js";

const ROBOTS = ["rover-01", "mule-01", "drone-01"];
let sent;
let lines;
let run;

beforeEach(() => {
  vi.useFakeTimers();
  sent = [];
  lines = [];
});
afterEach(() => run?.cancel());

/* A gateway that answers only when the test says so. */
function send(robotId, body, { signal }) {
  return new Promise((resolve, reject) => {
    const request = { robotId, body, signal, resolve, reject };
    signal.addEventListener("abort", () => reject(new Error("aborted")));
    sent.push(request);
  });
}

function start(robots = ROBOTS, cause = "stop_all") {
  run = startStop({ robots, cause, by: "Sam", send, onChange: (next) => (lines = next) });
}

const to = (robotId) => sent.filter((request) => request.robotId === robotId);
const open = (robotId) => to(robotId).filter((request) => !request.signal.aborted);
const line = (robotId) => lines.find((entry) => entry.robotId === robotId);
const wait = (ms) => vi.advanceTimersByTimeAsync(ms);

async function answer(robotId, latch_epoch = 13) {
  to(robotId)[0].resolve({ schema: "hive.stop_answer/v1", stop_id: run.stopId, latch_epoch });
  await wait(0);
}

const fleet = (robotId, stop, latch_epoch) => fleetStatus({ [robotId]: { stop, latch_epoch } });

test("the three requests leave in the same tick, with one stop_id and a valid body", () => {
  start();
  expect(sent.map((request) => request.robotId)).toEqual(ROBOTS);
  expect(new Set(sent.map((request) => request.body.stop_id))).toEqual(new Set([run.stopId]));
  for (const { body } of sent) checkPage(body);
  expect(sent[0].body).toMatchObject({ cause: "stop_all", by: "Sam" });
  expect(lines.map((entry) => entry.text)).toEqual(["stop sent", "stop sent", "stop sent"]);
});

test("a robot without an answer gets the same body every 0.2 s, and has at most two open requests", async () => {
  start(["rover-01"]);
  await wait(5 * RESEND_MS);
  expect(to("rover-01")).toHaveLength(6);
  expect(new Set(to("rover-01").map((request) => JSON.stringify(request.body))).size).toBe(1);
  const still = open("rover-01");
  expect(still).toEqual([to("rover-01")[0], to("rover-01")[5]]);
});

test("a slow answer to the first request counts, and ends the sending for that robot only", async () => {
  start();
  await wait(RED_MS + 100);
  expect(line("mule-01")).toMatchObject({ state: "no_answer", tone: "danger" });
  expect(line("mule-01").text).toBe("no answer, still sending. Use the physical stop.");
  await answer("mule-01");
  expect(line("mule-01")).toMatchObject({ state: "answered", text: "stop received" });
  const before = { mule: to("mule-01").length, rover: to("rover-01").length };
  await wait(3 * RESEND_MS);
  expect(to("mule-01")).toHaveLength(before.mule);
  expect(open("mule-01").filter((request) => request !== to("mule-01")[0])).toEqual([]);
  expect(to("rover-01")).toHaveLength(before.rover + 3);
});

test("a refused or failed request is no answer: the sending goes on without an end", async () => {
  start(["drone-01"]);
  to("drone-01")[0].reject(new Error("down"));
  await wait(20_000);
  expect(to("drone-01").length).toBeGreaterThan(90);
  expect(line("drone-01").state).toBe("no_answer");
});

test("a send that throws does not keep the stop from the other robots", async () => {
  const calls = [];
  run = startStop({
    robots: ROBOTS,
    cause: "stop_all",
    by: "Sam",
    onChange: (next) => (lines = next),
    send: (robotId) => {
      calls.push(robotId);
      if (robotId === "rover-01") throw new Error("broken");
      return new Promise(() => {});
    },
  });
  expect(calls).toEqual(ROBOTS);
  await wait(RESEND_MS);
  expect(calls.filter((robotId) => robotId === "rover-01")).toHaveLength(2);
});

test("only a status from after the answer, with that latch or a later one, says stopped", async () => {
  start(["rover-01"]);
  run.onFleet(fleet("rover-01", "confirmed", 13));
  expect(line("rover-01").state).toBe("sending");
  await answer("rover-01", 13);
  expect(line("rover-01").state).toBe("answered");
  run.onFleet(fleet("rover-01", "confirmed", 12));
  run.onFleet(fleet("rover-01", "confirmed", "unknown"));
  run.onFleet(fleet("rover-01", "stopping", 13));
  expect(line("rover-01").state).toBe("answered");
  await wait(RED_MS);
  expect(line("rover-01")).toMatchObject({ state: "slow", text: "stop received, not still yet" });
  run.onFleet(fleet("rover-01", "confirmed", 14));
  expect(line("rover-01")).toMatchObject({ state: "confirmed", text: "stopped (confirmed)", tone: "live" });
});

test("a drone that holds its place is confirmed as hovering", async () => {
  start(["drone-01"]);
  await answer("drone-01", 5);
  run.onFleet(fleet("drone-01", "holding", 5));
  expect(line("drone-01")).toMatchObject({ state: "holding", text: "hovers on the spot (confirmed)" });
});

test("no proof within 5 s says so, and a later proof still counts", async () => {
  start(["rover-01"]);
  await answer("rover-01", 13);
  await wait(CONFIRM_MS + RESEND_MS);
  expect(line("rover-01")).toMatchObject({ state: "not_confirmed", text: "not confirmed. Look at the robot.", tone: "danger" });
  expect(vi.getTimerCount()).toBe(0);
  run.onFleet(fleet("rover-01", "confirmed", 13));
  expect(line("rover-01").state).toBe("confirmed");
});

test("a robot that does not hold still is red at once", async () => {
  start(["rover-01"]);
  await answer("rover-01", 13);
  run.onFleet(fleet("rover-01", "confirmed", 13));
  run.onFleet(fleet("rover-01", "not_held", 13));
  expect(line("rover-01").state).toBe("not_confirmed");
});

test("without the fleet service the line says that nobody can confirm it", async () => {
  start(["rover-01"]);
  run.onFleet(null);
  await answer("rover-01", 13);
  await wait(CONFIRM_MS + RESEND_MS);
  expect(line("rover-01")).toMatchObject({ state: "no_view", tone: "danger" });
  run.onFleet(fleet("rover-01", "confirmed", 13));
  expect(line("rover-01").state).toBe("confirmed");
});

test("cancel ends the sending, drops the open requests and leaves no timer", async () => {
  start();
  await wait(RESEND_MS);
  const count = sent.length;
  const shown = lines;
  run.cancel();
  expect(sent.every((request) => request.signal.aborted)).toBe(true);
  expect(vi.getTimerCount()).toBe(0);
  await wait(RED_MS * 2);
  expect(sent).toHaveLength(count);
  expect(lines).toBe(shown);
});
