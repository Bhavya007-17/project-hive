// @vitest-environment jsdom
// The stop of the window: button, key, one robot, and the lines that follow the fleet status in the store.
import { act, fireEvent, render, renderHook, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { postStop } from "../api/gateway.js";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { fleetStatus } from "../testing/fixtures.js";
import { closeStopRun, onStop, stopAll, stopRobot, useStopKey, useStopRun } from "./useStop.js";

vi.mock("../api/gateway.js", () => ({ GATEWAYS: ["rover-01", "mule-01", "drone-01"], postStop: vi.fn() }));

const answers = (latch_epoch) => async (robotId, body) => ({ schema: "hive.stop_answer/v1", stop_id: body.stop_id, latch_epoch });
const silent = () => new Promise(() => {});
const conn = (service, up) => ({ conn: { ...getStore().conn, [service]: { up, since: 0 } } });

beforeEach(() => {
  vi.useFakeTimers();
  postStop.mockReset();
  postStop.mockImplementation(silent);
});
afterEach(() => act(() => closeStopRun()));

const wait = (ms) => act(() => vi.advanceTimersByTimeAsync(ms));
const states = (result) => Object.fromEntries(result.current.lines.map((line) => [line.robotId, line.state]));

test("STOP ALL goes to all three gateways without a name, a fleet status or any service", () => {
  setSlices({ conn: { ...getStore().conn, exec: { up: false, since: 0 }, fleet: { up: false, since: 0 } } });
  const { result } = renderHook(() => useStopRun());
  act(() => stopAll());
  expect(postStop.mock.calls.map(([robotId]) => robotId)).toEqual(["rover-01", "mule-01", "drone-01"]);
  const body = postStop.mock.calls[0][1];
  checkPage(body);
  expect(body).toMatchObject({ cause: "stop_all", by: "not named" });
  expect(result.current).toMatchObject({ stopId: body.stop_id, title: "STOP ALL" });
});

test("the proof comes from the fleet status in the store", async () => {
  setSlices({ ...conn("fleet", true), fleet: fleetStatus() });
  postStop.mockImplementation(answers(20));
  const { result } = renderHook(() => useStopRun());
  act(() => stopAll());
  await wait(0);
  expect(states(result)).toEqual({ "rover-01": "answered", "mule-01": "answered", "drone-01": "answered" });
  act(() => setSlices({ fleet: fleetStatus({ "rover-01": { stop: "confirmed", latch_epoch: 20 } }) }));
  expect(states(result)).toMatchObject({ "rover-01": "confirmed", "mule-01": "answered" });
});

test("when the fleet service goes down after the answer, the line says who is missing", async () => {
  setSlices({ ...conn("fleet", true), fleet: fleetStatus() });
  postStop.mockImplementation(answers(20));
  const { result } = renderHook(() => useStopRun());
  act(() => stopAll());
  await wait(1000);
  act(() => setSlices(conn("fleet", false)));
  await wait(4500);
  expect(states(result)).toEqual({ "rover-01": "no_view", "mule-01": "no_view", "drone-01": "no_view" });
});

test("a second press starts again with its own stop_id and ends the first run", async () => {
  const { result } = renderHook(() => useStopRun());
  act(() => stopAll());
  const first = result.current.stopId;
  act(() => stopAll());
  expect(result.current.stopId).not.toBe(first);
  expect(result.current.lines).toHaveLength(3);
  postStop.mockClear();
  await wait(200);
  expect(new Set(postStop.mock.calls.map(([, body]) => body.stop_id))).toEqual(new Set([result.current.stopId]));
});

test("stopping one robot sends to that robot only, and does not end an unanswered STOP ALL to the others", async () => {
  setName("Sam");
  postStop.mockImplementation((robotId, body) => (robotId === "mule-01" ? answers(20)(robotId, body) : silent()));
  const { result } = renderHook(() => useStopRun());
  act(() => stopAll());
  await wait(0);
  postStop.mockClear();
  act(() => stopRobot("rover-01"));
  expect(postStop.mock.calls.map(([robotId, body]) => [robotId, body.cause, body.by])).toEqual([["rover-01", "robot_stop", "Sam"]]);
  checkPage(postStop.mock.calls[0][1]);
  expect(result.current.title).toBe("Stop rover-01");
  expect(states(result)).toEqual({ "rover-01": "sending", "drone-01": "sending" });
  await wait(200);
  expect(postStop.mock.calls.slice(1).map(([robotId, body]) => [robotId, body.cause]).sort()).toEqual([
    ["drone-01", "stop_all"],
    ["rover-01", "robot_stop"],
    ["rover-01", "stop_all"],
  ]);
});

test("closing the list ends the sending", async () => {
  const { result } = renderHook(() => useStopRun());
  act(() => stopAll());
  act(() => closeStopRun());
  expect(result.current).toBeNull();
  postStop.mockClear();
  await wait(1000);
  expect(postStop).not.toHaveBeenCalled();
  expect(vi.getTimerCount()).toBe(0);
});

test("whoever holds a manual button hears of each stop", () => {
  const heard = vi.fn();
  const off = onStop(heard);
  stopAll();
  stopRobot("mule-01");
  expect(heard).toHaveBeenCalledTimes(2);
  off();
  stopAll();
  expect(heard).toHaveBeenCalledTimes(2);
});

function Screen() {
  useStopKey();
  return <input aria-label="goal" onKeyDown={(event) => event.stopPropagation()} />;
}

test("Escape is STOP ALL, also inside a field that keeps its keys, once per press", () => {
  const { unmount } = render(<Screen />);
  const field = screen.getByLabelText("goal");
  expect(fireEvent.keyDown(field, { key: "Escape" })).toBe(false); // false: the default was prevented
  expect(postStop).toHaveBeenCalledTimes(3);
  fireEvent.keyDown(field, { key: "Escape", repeat: true });
  fireEvent.keyDown(field, { key: "a" });
  expect(postStop).toHaveBeenCalledTimes(3);
  unmount();
  fireEvent.keyDown(document.body, { key: "Escape" });
  expect(postStop).toHaveBeenCalledTimes(3);
});

test("when the screens are gone, a stop that nobody answered goes on, and an answered one leaves no timer", async () => {
  const first = render(<Screen />);
  act(() => stopAll());
  first.unmount();
  postStop.mockClear();
  await wait(200);
  expect(postStop).toHaveBeenCalledTimes(3);
  act(() => closeStopRun());

  postStop.mockImplementation(answers(20));
  const second = render(<Screen />);
  act(() => stopAll());
  await wait(0);
  second.unmount();
  expect(vi.getTimerCount()).toBe(0);
});
