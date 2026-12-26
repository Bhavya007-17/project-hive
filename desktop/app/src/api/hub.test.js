// Tests the hub in the page, with a fake event stream, fake answers and fake windows.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { example, fleetStatus, logEvents, missionPlan } from "../testing/fixtures.js";
import { createHub } from "./hub.js";

const START = 1798114000; // what this computer's clock says, in seconds
const events = logEvents();

let sources;
let routes;
let asked;
let hub;
let ports;

class FakeEventSource {
  constructor(url) {
    Object.assign(this, { url, handlers: {}, closed: false });
    sources.push(this);
  }

  addEventListener(name, fn) {
    this.handlers[name] = fn;
  }

  close() {
    this.closed = true;
  }

  // What the other side does.
  open() {
    this.handlers.open({});
  }

  fail() {
    this.handlers.error({});
  }

  say(name, body) {
    if (!this.closed) this.handlers[name]({ data: JSON.stringify(body) });
  }
}

/** routes: path -> body, a function that gives one, or an Error. A promise answers later. */
async function fakeFetch(path, { signal }) {
  asked.push(path);
  const route = routes[path];
  const answer = Promise.resolve(typeof route === "function" ? route() : route);
  const aborted = new Promise((_, reject) => {
    signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
  });
  const body = await Promise.race([answer, aborted]);
  if (body instanceof Error) throw body;
  if (body instanceof Response) return body;
  if (body === undefined) return new Response("", { status: 404 });
  return new Response(JSON.stringify(body), { status: 200 });
}

function openWindow(id) {
  const port = { id, messages: [], slices: {}, onmessage: null };
  port.postMessage = (message) => {
    const copy = structuredClone(message);
    port.messages.push(copy);
    Object.assign(port.slices, copy.slices);
  };
  port.say = (message) => port.onmessage({ data: message });
  hub.connect(port);
  port.say({ type: "hello", id });
  ports.push(port);
  return port;
}

const start = () => {
  hub = createHub({
    fetch: fakeFetch,
    EventSource: FakeEventSource,
    setTimeout: (...args) => setTimeout(...args),
    clearTimeout: (id) => clearTimeout(id),
    reconnectMs: 1000,
  });
};

const wait = (ms) => vi.advanceTimersByTimeAsync(ms);
const settle = () => wait(25); // longer than the time in which messages to the windows are collected
const count = (path) => asked.filter((p) => p === path).length;
const streams = (name) => sources.filter((s) => s.url.startsWith(`/api/${name}/events`));
const missionStream = () => streams("exec").at(-1);
const fleetStream = () => streams("fleet").at(-1);
const state = (fields) => ({ schema: "hive.mission_state/v1", mission_id: "m12", state: "running", last_event: 0, ...fields });
const event = (seq, mission_id = "m12") => ({ ...events[0], seq, mission_id });

function later() {
  let resolve;
  const promise = new Promise((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

beforeEach(() => {
  vi.useFakeTimers({ now: START * 1000 });
  sources = [];
  asked = [];
  ports = [];
  routes = {
    "/api/exec/state": state(),
    "/api/composer/runs": [],
    "/api/composer/robots": [],
  };
});

afterEach(() => {
  hub.close();
  expect(vi.getTimerCount()).toBe(0);
});

describe("the mission stream", () => {
  it("asks for the state first and then for the whole log", async () => {
    const first = later();
    routes["/api/exec/state"] = () => first.promise;
    start();
    await wait(0);
    expect(streams("exec")).toHaveLength(0);
    first.resolve(state());
    await wait(0);
    expect(missionStream().url).toBe("/api/exec/events?after=0");
  });

  it("brings the sample mission to a window, with every plan", async () => {
    routes["/api/exec/state"] = state({ plan: missionPlan() });
    start();
    const window = openWindow("a");
    await settle();
    missionStream().open();
    for (const e of events) missionStream().say("log", e);
    await settle();
    expect(window.slices.log).toEqual(events);
    expect(window.slices.plans.map((p) => p.plan_version)).toContain(missionPlan().plan_version);
    expect(window.slices.mission.mission_id).toBe("m12");
    expect(window.slices.conn.exec).toEqual({ up: true, since: expect.any(Number) });
  });

  it("sends a burst of events in few messages", async () => {
    start();
    const window = openWindow("a");
    await settle();
    const before = window.messages.length;
    for (const e of events) missionStream().say("log", e);
    await settle();
    expect(window.messages.length - before).toBe(1);
  });

  it("drops an event that it already has", async () => {
    start();
    const window = openWindow("a");
    await settle();
    for (const seq of [1, 2, 2, 1, 3]) missionStream().say("log", event(seq));
    await settle();
    expect(window.slices.log.map((e) => e.seq)).toEqual([1, 2, 3]);
  });

  it("asks for the state at most every 250 ms, and once more for an event during a fetch", async () => {
    start();
    await settle();
    expect(count("/api/exec/state")).toBe(1);
    await wait(300);
    const slow = later();
    routes["/api/exec/state"] = () => slow.promise;
    missionStream().say("log", event(1));
    await wait(0);
    expect(count("/api/exec/state")).toBe(2); // the last one is old enough, so at once
    missionStream().say("log", event(2));
    missionStream().say("log", event(3));
    await wait(1000);
    expect(count("/api/exec/state")).toBe(2); // never two at a time
    routes["/api/exec/state"] = state({ last_event: 3 });
    slow.resolve(state({ last_event: 1 }));
    await wait(0);
    expect(count("/api/exec/state")).toBe(3);
    missionStream().say("log", event(4));
    await wait(200);
    expect(count("/api/exec/state")).toBe(3);
    await wait(60);
    expect(count("/api/exec/state")).toBe(4);
    await wait(2000);
    expect(count("/api/exec/state")).toBe(4);
  });

  it("opens again after the last event when the stream breaks", async () => {
    start();
    const window = openWindow("a");
    await settle();
    missionStream().open();
    missionStream().say("log", event(1));
    missionStream().say("log", event(2));
    await wait(500);
    const broken = missionStream();
    broken.fail();
    await settle();
    expect(broken.closed).toBe(true);
    expect(window.slices.conn.exec).toEqual({ up: false, since: START + 0.525 });
    await wait(970);
    expect(streams("exec")).toHaveLength(1);
    await wait(10);
    expect(missionStream().url).toBe("/api/exec/events?after=2");
    const before = count("/api/exec/state");
    missionStream().open();
    await settle();
    expect(window.slices.conn.exec.up).toBe(true);
    expect(window.slices.log.map((e) => e.seq)).toEqual([1, 2]);
    expect(count("/api/exec/state")).toBe(before + 1);
  });

  it("opens the stream even when the first answer fails, and says that the Executive is down", async () => {
    routes["/api/exec/state"] = new TypeError("fetch failed");
    start();
    const window = openWindow("a");
    await settle();
    missionStream().fail();
    await settle();
    expect(window.slices.conn.exec.up).toBe(false);
    expect(window.slices.mission).toBeNull();
  });

  it("asks again when the state fails while the stream is up", async () => {
    start();
    const window = openWindow("a");
    await settle();
    missionStream().open();
    await wait(300);
    routes["/api/exec/state"] = new TypeError("fetch failed");
    const before = count("/api/exec/state");
    missionStream().say("log", event(1));
    await wait(300);
    expect(count("/api/exec/state")).toBe(before + 1);
    routes["/api/exec/state"] = state({ last_event: 1 });
    await wait(1100);
    expect(count("/api/exec/state")).toBe(before + 2);
    expect(window.slices.mission.last_event).toBe(1);
  });

  it("does not take the words of an error answer for the state of the mission", async () => {
    routes["/api/exec/state"] = () => new Response(JSON.stringify({ detail: "The Executive is starting." }), { status: 503 });
    start();
    const window = openWindow("a");
    await settle();
    expect(window.slices.mission).toBeNull();
    expect(streams("exec")).toHaveLength(1);
  });

  it("gives up on an answer that takes more than 10 seconds", async () => {
    routes["/api/exec/state"] = () => new Promise(() => {});
    start();
    await wait(9900);
    expect(streams("exec")).toHaveLength(0);
    await wait(200);
    expect(streams("exec")).toHaveLength(1);
  });
});

describe("a new mission", () => {
  async function running() {
    start();
    const window = openWindow("a");
    await settle();
    missionStream().open();
    for (const seq of [1, 2, 3]) missionStream().say("log", event(seq));
    await wait(600);
    return window;
  }

  it("empties the log when its first event comes", async () => {
    const window = await running();
    routes["/api/exec/state"] = state({ mission_id: "m13", last_event: 1 });
    missionStream().say("log", event(1, "m13"));
    await settle();
    expect(window.slices.log).toEqual([event(1, "m13")]);
    expect(window.slices.mission.mission_id).toBe("m13");
    expect(streams("exec")).toHaveLength(1);
  });

  it("starts the log over when a state names it first", async () => {
    const window = await running();
    window.say({ type: "mission", state: state({ mission_id: "m13", last_event: 1 }) });
    await settle();
    expect(streams("exec").map((s) => s.closed)).toEqual([true, false]);
    expect(missionStream().url).toBe("/api/exec/events?after=0");
    expect(window.slices.log).toEqual([]);
    expect(window.slices.mission.mission_id).toBe("m13");
  });

  it("starts the log over when the first events were missed", async () => {
    const window = await running();
    missionStream().fail();
    await wait(1000);
    expect(missionStream().url).toBe("/api/exec/events?after=3");
    routes["/api/exec/state"] = state({ mission_id: "m13", last_event: 4 });
    missionStream().say("log", event(4, "m13"));
    expect(missionStream().url).toBe("/api/exec/events?after=0");
    missionStream().open();
    for (const seq of [1, 2, 3, 4]) missionStream().say("log", event(seq, "m13"));
    await settle();
    expect(window.slices.log.map((e) => `${e.mission_id} ${e.seq}`)).toEqual(["m13 1", "m13 2", "m13 3", "m13 4"]);
  });

  it("does not go back to the mission before when an answer was on its way", async () => {
    const window = await running();
    const slow = later();
    routes["/api/exec/state"] = () => slow.promise;
    window.say({ type: "reload", what: "mission" });
    await wait(0);
    window.say({ type: "mission", state: state({ mission_id: "m13", last_event: 1 }) });
    routes["/api/exec/state"] = state({ mission_id: "m13", last_event: 2 });
    slow.resolve(state({ last_event: 9 }));
    await wait(300);
    expect(window.slices.mission).toMatchObject({ mission_id: "m13", last_event: 2 });
    expect(streams("exec")).toHaveLength(2);
  });
});

describe("the fleet stream", () => {
  it("shows the newest status and keeps it while the connection is down", async () => {
    start();
    const window = openWindow("a");
    await settle();
    fleetStream().open();
    fleetStream().say("fleet", fleetStatus());
    await settle();
    expect(window.slices.fleet).toEqual(fleetStatus());
    fleetStream().fail();
    await wait(1025);
    expect(window.slices.conn.fleet.up).toBe(false);
    expect(window.slices.fleet).toEqual(fleetStatus());
    expect(streams("fleet").map((s) => s.url)).toEqual(["/api/fleet/events", "/api/fleet/events"]);
  });

  it("gives times of the services, and the age of a status to a window that opens later", async () => {
    start();
    await settle();
    fleetStream().open();
    fleetStream().say("fleet", { ...fleetStatus(), sent_at: START + 500 });
    await wait(3000);
    fleetStream().fail();
    const window = openWindow("b");
    expect(window.messages[0].fleetAge).toBeCloseTo(3);
    expect(window.slices.conn.fleet.since).toBeCloseTo(START + 503);
  });
});

describe("the Composer", () => {
  const run = (run_id, runState) => ({ run_id, robot_id: "rover-01", state: runState });
  const result = example("onboarding", "test_result--base-motion");

  it("asks once at the start and then every 10 seconds without a Composer tab", async () => {
    start();
    openWindow("a");
    await wait(9900);
    expect(count("/api/composer/runs")).toBe(1);
    await wait(200);
    expect(count("/api/composer/runs")).toBe(2);
    expect(count("/api/composer/robots")).toBe(2);
  });

  it("asks at once and every second while one window shows the Composer tab", async () => {
    start();
    const a = openWindow("a");
    const b = openWindow("b");
    await settle();
    a.say({ type: "composer", on: true });
    await wait(2100);
    expect(count("/api/composer/runs")).toBe(4);
    b.say({ type: "composer", on: true });
    a.say({ type: "composer", on: false });
    await wait(2000);
    expect(count("/api/composer/runs")).toBeGreaterThanOrEqual(6);
    b.say({ type: "bye", id: "b" });
    await wait(1100);
    const before = count("/api/composer/runs");
    await wait(5000);
    expect(count("/api/composer/runs")).toBe(before);
  });

  it("skips a turn while the last one runs", async () => {
    start();
    const window = openWindow("a");
    await settle();
    const slow = later();
    routes["/api/composer/runs"] = () => slow.promise;
    window.say({ type: "composer", on: true });
    await wait(3500);
    expect(count("/api/composer/runs")).toBe(2);
    slow.resolve([]);
    routes["/api/composer/runs"] = [];
    await wait(10);
    expect(count("/api/composer/runs")).toBe(3);
  });

  it("reads the results of the runs that have some, and of a finished run only once", async () => {
    routes["/api/composer/runs"] = [run("c7", "calibrating"), run("c8", "reviewing"), run("c6", "done")];
    routes["/api/composer/runs/c7/results"] = [result];
    routes["/api/composer/runs/c6/results"] = [];
    start();
    const window = openWindow("a");
    window.say({ type: "composer", on: true });
    await wait(2100);
    expect(window.slices.results).toEqual({ c7: [result], c6: [] });
    expect(count("/api/composer/runs/c8/results")).toBe(0);
    expect(count("/api/composer/runs/c6/results")).toBe(1);
    expect(count("/api/composer/runs/c7/results")).toBeGreaterThan(1);
  });

  it("still shows the results of a finished run after a turn that failed half way", async () => {
    routes["/api/composer/runs"] = [run("c6", "done"), run("c7", "calibrating")];
    routes["/api/composer/runs/c6/results"] = [result];
    routes["/api/composer/runs/c7/results"] = new TypeError("fetch failed");
    start();
    const window = openWindow("a");
    window.say({ type: "composer", on: true });
    await settle();
    expect(window.slices.conn.composer.up).toBe(false);
    routes["/api/composer/runs/c7/results"] = [];
    await wait(1100);
    expect(window.slices.conn.composer.up).toBe(true);
    expect(window.slices.results).toEqual({ c6: [result], c7: [] });
  });

  it("sends nothing while nothing changes", async () => {
    routes["/api/composer/robots"] = [example("onboarding", "robot_record--rover-live")];
    start();
    const window = openWindow("a");
    window.say({ type: "composer", on: true });
    await wait(500);
    const before = window.messages.length;
    await wait(3000);
    expect(window.messages.length).toBe(before);
  });

  it("says when the Composer is down and goes on asking", async () => {
    routes["/api/composer/runs"] = new TypeError("fetch failed");
    start();
    const window = openWindow("a");
    window.say({ type: "composer", on: true });
    await settle();
    expect(window.slices.conn.composer.up).toBe(false);
    expect(window.slices.runs).toBeNull();
    routes["/api/composer/runs"] = [];
    await wait(1100);
    expect(window.slices.conn.composer.up).toBe(true);
    expect(window.slices.runs).toEqual([]);
  });

  it("asks at once when a window sent a decision", async () => {
    start();
    const window = openWindow("a");
    await settle();
    window.say({ type: "reload", what: "composer" });
    window.say({ type: "reload", what: "composer" });
    await wait(0);
    expect(count("/api/composer/runs")).toBeGreaterThanOrEqual(2);
  });
});

describe("the windows", () => {
  it("counts them and makes the oldest the leader", async () => {
    start();
    const a = openWindow("a");
    expect(a.slices).toMatchObject({ windows: 1, leader: true });
    const b = openWindow("b");
    await settle();
    expect([a, b].map((w) => [w.slices.windows, w.slices.leader])).toEqual([
      [2, true],
      [2, false],
    ]);
    a.say({ type: "bye", id: "a" });
    await settle();
    expect(b.slices).toMatchObject({ windows: 1, leader: true });
    a.say({ type: "hello", id: "a" });
    await settle();
    expect(a.slices).toMatchObject({ windows: 2, leader: false });
  });

  it("forgets a window whose port closes without a bye", async () => {
    start();
    const a = openWindow("a");
    const b = openWindow("b");
    a.onclose();
    await settle();
    expect(b.slices).toMatchObject({ windows: 1, leader: true });
  });

  it("gives a later window everything at once and then only what changed", async () => {
    start();
    openWindow("a");
    await settle();
    missionStream().say("log", event(1));
    await settle();
    const b = openWindow("b");
    expect(b.slices.log).toHaveLength(1);
    expect(Object.keys(b.messages[0].slices).sort()).toEqual(
      ["conn", "fleet", "leader", "log", "mission", "plans", "results", "robots", "runs", "windows"].sort(),
    );
    await settle();
    const before = b.messages.length;
    fleetStream().say("fleet", fleetStatus());
    await settle();
    expect(b.messages.length).toBe(before + 1);
    expect(Object.keys(b.messages.at(-1).slices).sort()).toEqual(["fleet", "leader", "windows"]);
  });

  it("shows the answer that one window got to the others, and drops an older one", async () => {
    start();
    const a = openWindow("a");
    const b = openWindow("b");
    await settle();
    a.say({ type: "mission", state: state({ last_event: 7, state: "suspended" }) });
    a.say({ type: "mission", state: state({ last_event: 5 }) });
    await settle();
    expect(b.slices.mission).toMatchObject({ last_event: 7, state: "suspended" });
  });
});

it("stops everything on close", async () => {
  routes["/api/composer/runs"] = () => new Promise(() => {});
  start();
  const window = openWindow("a");
  await settle();
  hub.close();
  const before = asked.length;
  window.say({ type: "reload", what: "composer" });
  window.say({ type: "mission", state: state({ mission_id: "m13" }) });
  await wait(20000);
  expect(asked).toHaveLength(before);
  expect(sources.every((s) => s.closed)).toBe(true);
});
