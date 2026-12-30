// @vitest-environment jsdom
// Tests the link between a window and the shared worker, also together with the real hub.
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fleetStatus, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { NoSharedWorker, getClient, startClient, useComposerFeed } from "./client.js";
import { createHub } from "./hub.js";
import { getStore, setSlices } from "./store.js";
import { noteServerTime, serverNow } from "./time.js";

let port;
let client;

const fromHub = (slices, more) => port.onmessage({ data: { type: "slices", slices, ...more } });
const said = () => port.sent.map((message) => message.type);

beforeEach(() => {
  vi.useFakeTimers({ now: 1798114000000 });
  port = { sent: [], postMessage: (message) => port.sent.push(message), close: vi.fn() };
  client = null;
});

afterEach(() => {
  client?.close();
  noteServerTime(Date.now() / 1000);
  vi.unstubAllGlobals();
});

describe("startClient", () => {
  it("throws NoSharedWorker when the browser has none", () => {
    vi.stubGlobal("SharedWorker", undefined);
    expect(() => startClient()).toThrow(NoSharedWorker);
  });

  it("opens the one shared worker of the app", () => {
    const made = [];
    vi.stubGlobal(
      "SharedWorker",
      class {
        constructor(url, options) {
          made.push({ url: String(url), options, worker: this });
          this.port = port;
        }
      },
    );
    client = startClient();
    expect(made).toHaveLength(1);
    expect(made[0].url).toMatch(/worker\.js/);
    expect(made[0].options).toEqual({ type: "module", name: "hive" });
    expect(said()).toEqual(["hello"]);

    made[0].worker.onerror();
    const { conn } = getStore();
    expect([conn.exec.up, conn.fleet.up, conn.composer.up, conn.door2.up]).toEqual([false, false, false, null]);
  });

  it("says bye when the page goes and hello again when it comes back", () => {
    client = startClient(port);
    window.dispatchEvent(new Event("pageshow")); // the first one, right after loading
    expect(said()).toEqual(["hello"]);
    window.dispatchEvent(new Event("pagehide"));
    window.dispatchEvent(new Event("pageshow"));
    expect(said()).toEqual(["hello", "bye", "hello"]);
    expect(new Set(port.sent.map((message) => message.id)).size).toBe(1);
  });

  it("says nothing any more after close", () => {
    client = startClient(port);
    client.close();
    expect(said()).toEqual(["hello", "bye"]);
    expect(port.close).toHaveBeenCalled();
    window.dispatchEvent(new Event("pageshow"));
    getClient().reload("composer");
    expect(port.sent).toHaveLength(2);
  });
});

it("getClient does nothing before the start", () => {
  const idle = getClient();
  idle.publishMission(missionStateAt(33));
  idle.wantComposer(true);
  idle.reload("mission");
  idle.close();
  expect(getStore().mission).toBeNull();
});

describe("what the worker sends", () => {
  beforeEach(() => {
    client = startClient(port);
  });

  it("goes into the store, except the connection of this window's own socket", () => {
    const door2 = { up: true, since: 5 };
    setSlices({ conn: { ...getStore().conn, door2 } });
    const exec = { up: false, since: 9 };
    fromHub({ conn: { exec, fleet: exec, composer: exec }, windows: 2, leader: false });
    expect(getStore()).toMatchObject({ conn: { exec, door2 }, windows: 2, leader: false });
  });

  it("sets the clock by the fleet status and its age", () => {
    const status = fleetStatus();
    fromHub({ fleet: status });
    expect(serverNow()).toBeCloseTo(status.sent_at);
    fromHub({ fleet: status }, { fleetAge: 40 });
    expect(serverNow()).toBeCloseTo(status.sent_at + 40);
  });

  it("does not put an older state over the answer of a button", () => {
    const answer = missionStateAt(33);
    client.publishMission(answer);
    fromHub({ mission: { ...answer, last_event: answer.last_event - 1 } });
    expect(getStore().mission).toBe(answer);
  });

  it("is ignored when it is no slices message", () => {
    port.onmessage({ data: { type: "other" } });
    expect(getStore().windows).toBe(1);
  });
});

describe("publishMission", () => {
  beforeEach(() => {
    client = startClient(port);
  });

  it("shows the answer here at once and hands it to the worker", () => {
    const plan = missionPlan();
    const state = { ...missionStateAt(33), plan };
    getClient().publishMission(state);
    expect(getStore().mission).toEqual(state);
    expect(getStore().plans).toEqual([plan]);
    expect(port.sent.at(-1)).toEqual({ type: "mission", state });
  });

  it("starts with an empty thread for another mission", () => {
    setSlices({ mission: missionStateAt(33), log: [{ seq: 1 }], plans: [missionPlan()] });
    const next = { ...missionStateAt(33), mission_id: "m13", plan: undefined };
    getClient().publishMission(next);
    expect(getStore()).toMatchObject({ mission: { mission_id: "m13" }, log: [], plans: [] });
  });
});

describe("useComposerFeed", () => {
  const wants = () => port.sent.filter((message) => message.type === "composer").map((message) => message.on);

  it("asks for the Composer while at least one screen shows it", () => {
    client = startClient(port);
    const first = renderHook(() => useComposerFeed());
    const second = renderHook(() => useComposerFeed());
    first.unmount();
    expect(wants()).toEqual([true]);
    second.unmount();
    expect(wants()).toEqual([true, false]);
  });

  it("asks again after the page came back", () => {
    client = startClient(port);
    const { unmount } = renderHook(() => useComposerFeed());
    window.dispatchEvent(new Event("pagehide"));
    window.dispatchEvent(new Event("pageshow"));
    expect(said()).toEqual(["hello", "composer", "bye", "hello", "composer"]);
    unmount();
  });
});

it("works with the real hub", async () => {
  const sources = {};
  class FakeEventSource {
    constructor(url) {
      this.handlers = {};
      sources[url] = this;
    }

    addEventListener(name, fn) {
      this.handlers[name] = fn;
    }

    close() {}
  }
  const answers = { "/api/exec/state": missionStateAt(33), "/api/composer/runs": [], "/api/composer/robots": [] };
  const hub = createHub({
    fetch: async (path) => ({ ok: true, status: 200, json: async () => structuredClone(answers[path]) }),
    EventSource: FakeEventSource,
    setTimeout: (...args) => setTimeout(...args),
    clearTimeout: (id) => clearTimeout(id),
    reconnectMs: 1000,
  });
  const hubSide = { postMessage: (message) => port.onmessage?.({ data: structuredClone(message) }) };
  port.postMessage = (message) => hubSide.onmessage({ data: structuredClone(message) });
  hub.connect(hubSide);
  client = startClient(port);
  await vi.advanceTimersByTimeAsync(30);
  sources["/api/fleet/events"].handlers.fleet({ data: JSON.stringify(fleetStatus()) });
  await vi.advanceTimersByTimeAsync(30);
  expect(getStore().mission).toEqual(missionStateAt(33));
  expect(getStore().fleet).toEqual(fleetStatus());
  expect(getStore().robots).toEqual([]);
  client.publishMission({ ...missionStateAt(33), last_event: 9999, state: "suspended" });
  await vi.advanceTimersByTimeAsync(300);
  expect(getStore().mission.state).toBe("suspended");
  hub.close();
  expect(vi.getTimerCount()).toBe(0);
});
