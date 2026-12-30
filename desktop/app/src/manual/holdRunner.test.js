// Tests the hold runner against a small gateway that moves a robot, with the 0.5 s limit and the dead hold ids of the pages.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { RequestError } from "../api/request.js";
import { KEEPALIVE_MS, createHoldRunner } from "./holdRunner.js";

const DEADMAN_MS = 500;

const refusal = (code, text) =>
  new RequestError({ kind: "refused", status: 409, service: "rover-01", code, words: text });
const silence = () => new RequestError({ kind: "down", service: "rover-01", words: "The gateway of rover-01 does not answer." });

/* Moves while a living hold is fresh. A released hold id is dead for good. */
function fakeGateway() {
  const dead = new Set();
  let moving = null;
  let watchdog = null;
  const halt = () => {
    clearTimeout(watchdog);
    moving = null;
  };
  return {
    bodies: [],
    get moving() {
      return moving;
    },
    take(body) {
      this.bodies.push(body);
      if (!body.pressed) {
        dead.add(body.hold_id);
        if (moving?.hold_id === body.hold_id) halt();
        return;
      }
      if (dead.has(body.hold_id)) return;
      clearTimeout(watchdog);
      moving = body;
      watchdog = setTimeout(halt, DEADMAN_MS);
    },
  };
}

function setUp({ answer = async () => ({ accepted: true }) } = {}) {
  const gateway = fakeGateway();
  const calls = [];
  const changes = [];
  const beacon = vi.fn((robotId, body) => {
    gateway.take(body);
    return true;
  });
  const send = vi.fn((robotId, body, options) => {
    calls.push({ robotId, body, options });
    gateway.take(body);
    return answer(body, calls.length, options);
  });
  const runner = createHoldRunner({ send, beacon, onChange: (change) => changes.push(change) });
  const pressed = () => calls.filter((c) => c.body.pressed);
  const released = () => calls.filter((c) => !c.body.pressed);
  return { runner, gateway, calls, changes, beacon, pressed, released };
}

const later = (ms) => vi.advanceTimersByTimeAsync(ms);
const states = (changes) => changes.map((c) => c.state);

beforeEach(() => vi.useFakeTimers());
afterEach(() => expect(vi.getTimerCount()).toBe(0));

describe("one hold", () => {
  it("sends the press at once and repeats the same body every 0.25 s", async () => {
    const { runner, calls, gateway } = setUp();
    runner.press("rover-01", "drive_forward", "Sam");
    expect(calls).toHaveLength(1);
    expect(checkPage(calls[0].body)).toBeTruthy();
    expect(calls[0].robotId).toBe("rover-01");
    expect(calls[0].body).toMatchObject({ schema: "hive.manual_hold/v1", by: "Sam", button: "drive_forward", pressed: true });

    await later(KEEPALIVE_MS * 8);
    expect(calls).toHaveLength(9);
    expect(new Set(calls.map((c) => JSON.stringify(c.body))).size).toBe(1);
    expect(gateway.moving).not.toBeNull();
    runner.release();
  });

  it("ends with one release under the same hold id, and nothing is sent after it", async () => {
    const { runner, calls, changes, released, gateway } = setUp();
    runner.press("rover-01", "drive_forward", "Sam");
    await later(600);
    runner.release();
    expect(gateway.moving).toBeNull();
    const before = calls.length;
    expect(calls.at(-1).body).toEqual({ ...calls[0].body, pressed: false });
    expect(calls.at(-1).options).toEqual({ keepalive: true });
    expect(checkPage(calls.at(-1).body)).toBeTruthy();

    runner.release();
    await later(2000);
    expect(calls).toHaveLength(before);
    expect(released()).toHaveLength(1);
    expect(states(changes)).toEqual(["pressing", "held", "idle"]);
    expect(runner.current()).toBeNull();
  });

  it("says who holds what while it is held", async () => {
    const { runner } = setUp();
    runner.press("mule-01", "turn_left", "Sam");
    expect(runner.current()).toEqual({ robotId: "mule-01", button: "turn_left", state: "pressing" });
    await later(1);
    expect(runner.current()).toEqual({ robotId: "mule-01", button: "turn_left", state: "held" });
    runner.release();
  });

  it("calls the browser's own timers in a way a browser accepts", () => {
    vi.stubGlobal("setInterval", function likeABrowser() {
      if (this !== undefined && this !== globalThis) throw new TypeError("Illegal invocation");
      return 7;
    });
    vi.stubGlobal("clearInterval", vi.fn());
    const { runner } = setUp();
    runner.press("rover-01", "drive_forward", "Sam");
    runner.release();
    expect(clearInterval).toHaveBeenCalledWith(7);
    vi.unstubAllGlobals();
  });
});

describe("slow answers", () => {
  it("keeps at most two requests open and does not queue the others", async () => {
    const answers = [];
    const { runner, pressed } = setUp({ answer: (body) => (body.pressed ? new Promise((done) => answers.push(done)) : Promise.resolve({})) });
    runner.press("rover-01", "drive_forward", "Sam");
    await later(KEEPALIVE_MS * 3);
    expect(pressed()).toHaveLength(2);
    answers[0]({ accepted: true });
    await later(1);
    expect(pressed()).toHaveLength(2);
    await later(KEEPALIVE_MS);
    expect(pressed()).toHaveLength(3);
    runner.release();
  });

  it("takes the open keep-alives back at the release, and ignores their late answers", async () => {
    const waiting = [];
    const { runner, calls, changes } = setUp({
      answer: (body) => (body.pressed ? new Promise((done, fail) => waiting.push({ done, fail })) : Promise.resolve({})),
    });
    runner.press("rover-01", "drive_forward", "Sam");
    const { signal } = calls[0].options;
    expect(signal.aborted).toBe(false);
    runner.release();
    expect(signal.aborted).toBe(true);
    waiting[0].done({ accepted: true });
    await later(1);
    expect(states(changes)).toEqual(["pressing", "idle"]);
  });
});

describe("the gateway says no or nothing", () => {
  it("a refused press stops the repeats and hands on the words", async () => {
    const error = refusal("latched", "The robot is stopped. Re-arm it first.");
    const { runner, pressed, changes } = setUp({ answer: (body) => (body.pressed ? Promise.reject(error) : Promise.resolve({})) });
    runner.press("rover-01", "drive_forward", "Sam");
    await later(2000);
    expect(pressed()).toHaveLength(1);
    expect(changes.at(-1)).toEqual({ robotId: "rover-01", button: "drive_forward", state: "refused", error });
    expect(runner.current()).toBeNull();
  });

  it("a refusal in the middle of a hold ends the motion at once", async () => {
    const answer = async (body, n) => (n === 3 ? Promise.reject(refusal("wrong_mode", "The safety pilot flies.")) : {});
    const { runner, gateway, changes, released } = setUp({ answer });
    runner.press("rover-01", "drive_forward", "Sam");
    await later(501);
    expect(states(changes)).toEqual(["pressing", "held", "refused"]);
    expect(released()).toHaveLength(1);
    expect(gateway.moving).toBeNull();
  });

  it("a lost answer stops the repeats, sends the end, and says that the robot stops by itself", async () => {
    let down = false;
    const { runner, gateway, changes, pressed } = setUp({ answer: async () => (down ? Promise.reject(silence()) : { accepted: true }) });
    runner.press("rover-01", "drive_forward", "Sam");
    await later(300);
    expect(gateway.moving).not.toBeNull();
    down = true;
    await later(KEEPALIVE_MS);
    expect(gateway.moving).toBeNull();
    const sent = pressed().length;
    await later(2000);
    expect(pressed()).toHaveLength(sent);
    expect(states(changes)).toEqual(["pressing", "held", "lost"]);
    expect(changes.at(-1).error.words).toBe("The gateway does not answer. The robot stops by itself within 0.5 s.");
  });

  it("an answer the app cannot use ends the hold with its own words", async () => {
    const error = new RequestError({ kind: "failed", status: 500, service: "rover-01", words: "The gateway of rover-01 refused the request (HTTP 500)." });
    const { runner, gateway, changes } = setUp({ answer: (body) => (body.pressed ? Promise.reject(error) : Promise.resolve({})) });
    runner.press("rover-01", "drive_forward", "Sam");
    await later(1);
    expect(changes.at(-1)).toMatchObject({ state: "lost", error });
    expect(gateway.moving).toBeNull();
  });

  it("a fault inside the send function ends the hold too", async () => {
    const answer = (body) => (body.pressed ? body.no.field : Promise.resolve({}));
    const { runner, changes } = setUp({ answer });
    runner.press("rover-01", "drive_forward", "Sam");
    await later(1);
    expect(changes.at(-1).state).toBe("lost");
    expect(changes.at(-1).error.words).toMatch(/stops by itself/);
    expect(runner.current()).toBeNull();
  });

  it.each([
    ["without an answer is said", silence(), "lost"],
    ["that is refused says nothing, because the hold is over already", refusal("latched", "Stopped."), "idle"],
  ])("a release %s, and is not sent again", async (_, error, last) => {
    const { runner, changes, released } = setUp({ answer: async (body) => (body.pressed ? {} : Promise.reject(error)) });
    runner.press("rover-01", "drive_forward", "Sam");
    await later(1);
    runner.release();
    await later(1000);
    expect(released()).toHaveLength(1);
    expect(states(changes)).toEqual(["pressing", "held", "idle", ...(last === "lost" ? ["lost"] : [])]);
    if (last === "lost") expect(changes.at(-1).error.words).toMatch(/stops by itself within 0.5 s/);
  });

  it("a lost release of an older hold does not touch the hold that runs now", async () => {
    const { runner, changes } = setUp({ answer: async (body) => (body.pressed ? {} : Promise.reject(silence())) });
    runner.press("rover-01", "drive_forward", "Sam");
    runner.press("rover-01", "turn_left", "Sam");
    await later(1);
    expect(states(changes)).toEqual(["pressing", "idle", "pressing", "held"]);
    expect(runner.current().button).toBe("turn_left");
    runner.release();
    await later(1);
  });
});

describe("a second press", () => {
  it("releases the first button before the new hold starts, with a new hold id", async () => {
    const { runner, calls, gateway } = setUp();
    runner.press("rover-01", "drive_forward", "Sam");
    runner.press("rover-01", "turn_left", "Sam");
    expect(calls.map((c) => [c.body.button, c.body.pressed])).toEqual([
      ["drive_forward", true],
      ["drive_forward", false],
      ["turn_left", true],
    ]);
    expect(calls[2].body.hold_id).not.toBe(calls[0].body.hold_id);
    expect(gateway.moving.button).toBe("turn_left");
    await later(KEEPALIVE_MS);
    expect(calls.at(-1).body.button).toBe("turn_left");
    expect(calls).toHaveLength(4);
    runner.release();
    expect(gateway.moving).toBeNull();
  });
});

describe("the page goes away", () => {
  it("sends the end as a beacon and stops the repeats", async () => {
    const { runner, gateway, beacon, calls, changes } = setUp();
    runner.press("rover-01", "drive_forward", "Sam");
    await later(1);
    runner.leave();
    expect(beacon).toHaveBeenCalledTimes(1);
    const [robotId, body] = beacon.mock.calls[0];
    expect(robotId).toBe("rover-01");
    expect(checkPage(body)).toBeTruthy();
    expect(body).toEqual({ ...calls[0].body, pressed: false });
    expect(gateway.moving).toBeNull();
    await later(1000);
    runner.leave();
    expect(calls).toHaveLength(1);
    expect(beacon).toHaveBeenCalledTimes(1);
    expect(changes.at(-1).state).toBe("idle");
  });

  it("sends a release that has no answer yet once more as a beacon", async () => {
    let answerRelease;
    const { runner, beacon, calls } = setUp({ answer: (body) => (body.pressed ? Promise.resolve({}) : new Promise((done) => (answerRelease = done))) });
    runner.press("rover-01", "drive_forward", "Sam");
    runner.release();
    runner.leave();
    expect(beacon).toHaveBeenCalledWith("rover-01", { ...calls[0].body, pressed: false });
    answerRelease({});
    await later(1);
    runner.leave();
    expect(beacon).toHaveBeenCalledTimes(1);
  });

  it("close ends the hold and takes no press after it", async () => {
    const { runner, calls, changes } = setUp();
    runner.press("rover-01", "drive_forward", "Sam");
    runner.close();
    runner.press("rover-01", "drive_forward", "Sam");
    await later(1000);
    expect(calls.map((c) => c.body.pressed)).toEqual([true, false]);
    expect(states(changes)).toEqual(["pressing", "idle"]);
  });
});
