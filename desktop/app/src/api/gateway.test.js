// @vitest-environment jsdom
// Tests what goes to one gateway: path, page, time limit, and what must still leave when the page closes.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { example } from "../testing/fixtures.js";
import * as gateway from "./gateway.js";
import { setName } from "./session.js";

let calls;
let answer;

/** Answers at once, or never when answer is null. An abort ends the request, as in a browser. */
function fakeFetch(path, init) {
  calls.push({ path, method: init.method, keepalive: Boolean(init.keepalive), body: init.body && JSON.parse(init.body) });
  if (answer) return Promise.resolve({ status: 200, ok: true, text: async () => JSON.stringify(answer) });
  return new Promise((resolve, reject) => {
    init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
  });
}

beforeEach(() => {
  calls = [];
  answer = { ok: true };
  vi.stubGlobal("fetch", fakeFetch);
});

afterEach(() => vi.unstubAllGlobals());

describe("postStop", () => {
  const body = example("gateway", "stop_request--stop-all");

  it("leaves in the same tick and asks for no name", async () => {
    const sending = gateway.GATEWAYS.map((id) => gateway.postStop(id, body));
    expect(calls.map((c) => c.path)).toEqual(["/api/gw/rover-01/stop", "/api/gw/mule-01/stop", "/api/gw/drone-01/stop"]);
    expect(calls[0]).toMatchObject({ method: "POST", keepalive: true, body });
    await Promise.all(sending);
  });

  it("gives up after 6 seconds", async () => {
    vi.useFakeTimers();
    answer = null;
    const failed = vi.fn();
    gateway.postStop("rover-01", body).catch(failed);
    await vi.advanceTimersByTimeAsync(5900);
    expect(failed).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(200);
    expect(failed.mock.calls[0][0]).toMatchObject({ kind: "down", service: "rover-01" });
  });

  it("can be canceled by the caller", async () => {
    answer = null;
    const controller = new AbortController();
    const sending = gateway.postStop("rover-01", body, { signal: controller.signal });
    controller.abort();
    await expect(sending).rejects.toMatchObject({ kind: "aborted" });
  });
});

describe("rearm", () => {
  it("names the person, the stop it answers and the look at the robot", async () => {
    setName("Sam");
    await gateway.rearm("rover-01", { latchEpoch: 7, looked: true });
    expect(calls[0]).toMatchObject({ method: "POST", path: "/api/gw/rover-01/rearm" });
    expect(calls[0].body).toEqual({
      schema: "hive.rearm_request/v1",
      rearm_id: expect.stringMatching(/^rearm-[0-9a-f]{8}$/),
      by: "Sam",
      latch_epoch: 7,
      looked_at_robot: true,
    });
    checkPage(calls[0].body);
  });

  it("does not say that the person looked when the box was not ticked", async () => {
    setName("Sam");
    await gateway.rearm("rover-01", { latchEpoch: 7 });
    expect(calls[0].body.looked_at_robot).toBe(false);
    checkPage(calls[0].body);
  });
});

describe("postHold", () => {
  it("gives up after 1 second, because the next message is due", async () => {
    vi.useFakeTimers();
    answer = null;
    const failed = vi.fn();
    gateway.postHold("rover-01", example("gateway", "manual_hold--forward")).catch(failed);
    await vi.advanceTimersByTimeAsync(1100);
    expect(failed.mock.calls[0][0]).toMatchObject({ kind: "down" });
  });

  it("keeps only the release alive when the page closes", async () => {
    await gateway.postHold("rover-01", example("gateway", "manual_hold--forward"));
    await gateway.postHold("rover-01", example("gateway", "manual_hold--release"));
    expect(calls.map((c) => c.keepalive)).toEqual([false, true]);
    expect(calls.map((c) => c.path)).toEqual(["/api/gw/rover-01/manual", "/api/gw/rover-01/manual"]);
  });
});

it("beaconHold hands the release to the browser as JSON", async () => {
  const sendBeacon = vi.fn(() => true);
  vi.stubGlobal("navigator", { sendBeacon });
  const body = example("gateway", "manual_hold--release");
  expect(gateway.beaconHold("rover-01", body)).toBe(true);
  const [path, blob] = sendBeacon.mock.calls[0];
  expect(path).toBe("/api/gw/rover-01/manual");
  expect(blob.type).toBe("application/json");
  const text = await new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.readAsText(blob);
  });
  expect(JSON.parse(text)).toEqual(body);
});

it("handBack gives the robot back to its agent", async () => {
  setName("Sam");
  await gateway.handBack("rover-01");
  expect(calls[0]).toMatchObject({
    method: "PUT",
    path: "/api/gw/rover-01/mode",
    body: { schema: "hive.mode_request/v1", mode: "agent", by: "Sam" },
  });
  checkPage(calls[0].body);
});

it("flightSettings reads the drone", async () => {
  answer = example("gateway", "flight_settings--read");
  await expect(gateway.flightSettings()).resolves.toEqual(answer);
  expect(calls[0]).toMatchObject({ method: "GET", path: "/api/gw/drone-01/params" });
});
