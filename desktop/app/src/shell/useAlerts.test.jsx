// @vitest-environment jsdom
// The call to a person: title and count in every window, tone and notification once and in one window only.
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { setSlices } from "../api/store.js";
import { example, fleetStatus, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { useAlerts } from "./useAlerts.js";

let notes;
let tones;
let closedAudio;

class FakeNotification {
  static permission = "granted";

  constructor(title, options) {
    Object.assign(this, { title, ...options, closed: false });
    notes.push(this);
  }

  close() {
    this.closed = true;
  }
}

class FakeAudio {
  currentTime = 0;
  state = "running";
  destination = {};

  createGain() {
    return { gain: { setValueAtTime() {}, linearRampToValueAtTime() {} }, connect() {} };
  }

  createOscillator() {
    const tone = { frequency: {}, connect() {}, start() {}, stop: (at) => tones.push(at) };
    return tone;
  }

  close() {
    closedAudio += 1;
    return Promise.resolve();
  }
}

beforeEach(() => {
  notes = [];
  tones = [];
  closedAudio = 0;
  FakeNotification.permission = "granted";
  vi.stubGlobal("Notification", FakeNotification);
  vi.stubGlobal("AudioContext", FakeAudio);
  window.focus = vi.fn();
});
afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

const planning = () => ({ mission: missionStateAt(19), plans: [] });
const approval = () => ({ mission: missionStateAt(31), plans: [missionPlan()] });

test("a new item gives one tone, one notification and the count in the title", () => {
  setSlices(planning());
  const { result, rerender } = renderHook(() => useAlerts());
  expect(document.title).toBe("Hive");
  act(() => setSlices(approval()));
  expect(result.current.items.map((item) => item.id)).toEqual(["plan-1"]);
  expect(document.title).toBe("(1) Hive");
  expect(notes.map((note) => [note.tag, note.title])).toEqual([["plan-1", "A plan waits for your approval"]]);
  expect(tones).toEqual([0.2]);
  rerender();
  act(() => setSlices({ fleet: fleetStatus() }));
  expect(notes).toHaveLength(1);
  expect(tones).toHaveLength(1);
});

test("what already waited when the page opened is counted, without a sound", () => {
  const { result } = renderHook(() => useAlerts());
  act(() => setSlices(approval()));
  expect(result.current.items).toHaveLength(1);
  expect(document.title).toBe("(1) Hive");
  expect([notes, tones]).toEqual([[], []]);
  act(() => setSlices({ runs: [example("onboarding", "onboarding_run--waits-for-person")] }));
  expect(document.title).toBe("(2) Hive");
  expect([notes, tones]).toEqual([[], []]);
});

test("items of the same update make one tone together", () => {
  setSlices({ mission: missionStateAt(33), plans: [missionPlan()], runs: [] });
  renderHook(() => useAlerts());
  act(() =>
    setSlices({
      mission: missionStateAt(77),
      runs: [example("onboarding", "onboarding_run--waits-for-person")],
    }),
  );
  expect(notes).toHaveLength(2);
  expect(tones).toHaveLength(1);
});

test("a window that is not the leader counts, but does not call", () => {
  setSlices({ ...planning(), leader: false });
  renderHook(() => useAlerts());
  act(() => setSlices(approval()));
  expect(document.title).toBe("(1) Hive");
  expect([notes, tones]).toEqual([[], []]);
  act(() => setSlices({ leader: true }));
  expect([notes, tones]).toEqual([[], []]);
});

test("an answered item leaves the count and takes its notification away", () => {
  setSlices(planning());
  renderHook(() => useAlerts());
  act(() => setSlices(approval()));
  act(() => setSlices({ mission: missionStateAt(33) }));
  expect(document.title).toBe("Hive");
  expect(notes[0].closed).toBe(true);
});

test("a robot that stops during a mission calls, and a click opens its card", () => {
  const armed = (stop) => fleetStatus({ "rover-01": { stop, latch_epoch: 13 } });
  setSlices({ mission: missionStateAt(33), plans: [missionPlan()], fleet: armed("none") });
  renderHook(() => useAlerts());
  act(() => setSlices({ fleet: armed("stopping") }));
  act(() => setSlices({ fleet: armed("confirmed") }));
  expect(notes.map((note) => note.tag)).toEqual(["stop-rover-01-13"]);
  notes[0].onclick();
  expect(window.focus).toHaveBeenCalled();
  expect(window.location.hash).toBe("#/fleet/rover-01");
});

test("a robot counts as still stopped only by a fresh fleet status", () => {
  const seen = (secondsAgo) => ({ ...fleetStatus(), sent_at: Date.now() / 1000 - secondsAgo });
  setSlices({ mission: missionStateAt(33), plans: [missionPlan()], fleet: seen(0) });
  const { result } = renderHook(() => useAlerts());
  expect(result.current.items.map((item) => item.id)).toEqual(["rearm-rover-01", "rearm-drone-01"]);
  act(() => setSlices({ fleet: seen(600) }));
  expect(result.current.items).toEqual([]);
});

test("a gap in the fleet status does not make a robot that is still stopped call again", () => {
  const seen = (secondsAgo, robots) => ({ ...fleetStatus(robots), sent_at: Date.now() / 1000 - secondsAgo });
  const armed = { stop: "none", mode: "agent" };
  setSlices({ mission: missionStateAt(33), plans: [missionPlan()], fleet: null });
  renderHook(() => useAlerts());
  act(() => setSlices({ fleet: seen(0) }));
  expect(document.title).toBe("(2) Hive");
  act(() => setSlices({ fleet: seen(4) }));
  expect(document.title).toBe("Hive");
  act(() => setSlices({ fleet: seen(0) }));
  expect(document.title).toBe("(2) Hive");
  expect(notes.map((note) => [note.tag, note.closed])).toEqual([["rearm-rover-01", false], ["rearm-drone-01", false]]);
  expect(tones).toHaveLength(1);
  act(() => setSlices({ fleet: seen(0, { "rover-01": armed, "drone-01": armed }) }));
  expect(notes.every((note) => note.closed)).toBe(true);
});

const seenNow = (robots) => ({ ...fleetStatus(robots), sent_at: Date.now() / 1000 });
const unheard = { stop: "unknown", latch_epoch: "unknown", mode: "unknown" };
const tags = () => notes.map((note) => note.tag);

test("a gateway that is silent for a moment does not make its robot call again", () => {
  setSlices({ mission: missionStateAt(33), plans: [missionPlan()], fleet: null });
  renderHook(() => useAlerts());
  act(() => setSlices({ fleet: seenNow() }));
  for (let time = 0; time < 2; time += 1) {
    act(() => setSlices({ fleet: seenNow({ "rover-01": unheard }) }));
    act(() => setSlices({ fleet: seenNow({ "rover-01": unheard }) }));
    act(() => setSlices({ fleet: seenNow() }));
  }
  expect(tags()).toEqual(["rearm-rover-01", "rearm-drone-01"]);
  expect(tones).toHaveLength(1);
  act(() => setSlices({ fleet: seenNow({ "rover-01": { stop: "none", mode: "agent" } }) }));
  expect(notes.map((note) => note.closed)).toEqual([true, false]);
});

test("a robot that a red button stopped calls once, also when its gateway is silent in between", () => {
  const running = { "drone-01": { stop: "none", mode: "agent" } };
  const rover = (stop, latch_epoch) => seenNow({ ...running, "rover-01": { stop, latch_epoch, mode: "agent" } });
  setSlices({ mission: missionStateAt(33), plans: [missionPlan()], fleet: rover("none", 12) });
  renderHook(() => useAlerts());
  act(() => setSlices({ fleet: rover("confirmed", 13) }));
  act(() => setSlices({ fleet: seenNow({ ...running, "rover-01": unheard }) }));
  act(() => setSlices({ fleet: rover("confirmed", 13) }));
  expect(tags()).toEqual(["stop-rover-01-13"]);
  act(() => setSlices({ fleet: rover("confirmed", 14) }));
  expect(tags()).toEqual(["stop-rover-01-13", "stop-rover-01-14"]);
});

test.each([
  ["held", () => ({ ...missionStateAt(33), state: "suspended", suspend_cause: "lead_hold" })],
  ["over", () => missionStateAt(333)],
])("a mission that is %s says no more that a robot is still stopped, also with an old fleet status", (_, after) => {
  setSlices({ mission: missionStateAt(33), plans: [missionPlan()], fleet: null });
  renderHook(() => useAlerts());
  act(() => setSlices({ fleet: seenNow() }));
  act(() => setSlices({ fleet: { ...seenNow(), sent_at: Date.now() / 1000 - 4 } }));
  const still = () => notes.filter((note) => note.tag.startsWith("rearm-")).map((note) => note.closed);
  expect(still()).toEqual([false, false]);
  act(() => setSlices({ mission: after() }));
  expect(still()).toEqual([true, true]);
  act(() => setSlices({ mission: { ...missionStateAt(33), mission_id: "m13" }, fleet: seenNow() }));
  expect(still()).toEqual([true, true, false, false]);
});

test("a browser that refuses notifications still counts and sounds, and the app is told", () => {
  FakeNotification.permission = "denied";
  setSlices(planning());
  const { result } = renderHook(() => useAlerts());
  act(() => setSlices(approval()));
  expect(result.current.blocked).toBe(true);
  expect(notes).toEqual([]);
  expect(tones).toHaveLength(1);
});

test("a browser without notifications and without sound does not break", () => {
  vi.stubGlobal("Notification", undefined);
  vi.stubGlobal("AudioContext", undefined);
  setSlices(planning());
  const { result } = renderHook(() => useAlerts());
  act(() => setSlices(approval()));
  expect(result.current).toMatchObject({ blocked: true, items: [{ id: "plan-1" }] });
});

test("the title and the sound end with the page", () => {
  setSlices(planning());
  const { unmount } = renderHook(() => useAlerts());
  act(() => setSlices(approval()));
  unmount();
  expect(document.title).toBe("Hive");
  expect(closedAudio).toBe(1);
});
