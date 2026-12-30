// The player: the clock, the waits for a person, and what may come before its turn.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createPerson, createPlayer } from "./player.mjs";

const stop = (robot) => `POST /api/gw/${robot}/stop`;
const rearm = (robot) => `POST /api/gw/${robot}/rearm`;
const RESUME = "POST /api/exec/mission/resume";
const show = (t, name) => ({ t, name, from: "exec", to: "app.mission", person: false });
const ask = (t, carrier, name = carrier) => ({ t, name, carrier, from: "app.mission", to: "exec", person: true });
const reply = (t, carrier, name) => ({ t, name, carrier, from: "exec", to: "app.mission", person: false });

function play(lines, options = {}) {
  const played = [];
  const waits = [];
  const onEnd = vi.fn();
  const player = createPlayer({
    lines, epoch: 1000, speed: 10, ...options, onEnd,
    onLine: (line, extra) => played.push([line.name, extra]),
    onWait: (line) => waits.push(line.name),
  });
  return { player, played, waits, onEnd, names: () => played.map(([name]) => name) };
}

beforeEach(() => void vi.useFakeTimers());
afterEach(() => void vi.useRealTimers());

const GO = "POST /api/exec/missions";
const LINES = [show(0, "a"), show(10, "b"), ask(20, GO, "go"), reply(21, GO, "gone"), show(30, "c")];

describe("the clock", () => {
  it("plays each line at its time, ten mission seconds in one real second", () => {
    const { player, names } = play(LINES);
    player.start();
    vi.advanceTimersByTime(0);
    expect(names()).toEqual(["a"]);
    vi.advanceTimersByTime(500);
    expect(player.now()).toBeCloseTo(1005, 3);
    expect(names()).toEqual(["a"]);
    vi.advanceTimersByTime(500);
    expect(names()).toEqual(["a", "b"]);
  });

  it("stands while a person is needed, however long that takes", () => {
    const { player, names, waits } = play(LINES);
    player.start();
    vi.advanceTimersByTime(60_000);
    expect(waits).toEqual(["go"]);
    expect(player.waiting().name).toBe("go");
    expect(player.now()).toBe(1020);
    expect(names()).toEqual(["a", "b"]);
  });

  it("plays the rest after the person, and says once that the lines are used up", () => {
    const { player, played, names, onEnd } = play(LINES);
    player.start();
    vi.advanceTimersByTime(2000);
    const { answer } = player.accept("POST", "/api/exec/missions", { words: "mine" });
    expect(answer.name).toBe("gone");
    expect(played[2]).toEqual(["go", { body: { words: "mine" } }]);
    expect(names()).toEqual(["a", "b", "go", "gone"]);
    vi.advanceTimersByTime(10_000);
    expect(names().at(-1)).toBe("c");
    expect(onEnd).toHaveBeenCalledTimes(1);
  });

  it("needs no time at speed 0", () => {
    const { player, waits } = play(LINES, { speed: 0 });
    const before = Date.now();
    player.start();
    vi.runAllTimers();
    expect(waits).toEqual(["go"]);
    expect(Date.now() - before).toBeLessThan(50); // 20 mission seconds would be 2000
  });

  it("plays the lines before the start time at once, with the scripted person", () => {
    const { player, played } = play(LINES, { at: 25 });
    player.start();
    expect(played.map(([name]) => name)).toEqual(["a", "b", "go", "gone"]);
    expect(played[2][1]).toMatchObject({ byScript: true });
    expect(player.now()).toBe(1025);
  });

  it("stands while it is paused", () => {
    const { player, names } = play(LINES);
    player.start();
    vi.advanceTimersByTime(500);
    player.pause();
    vi.advanceTimersByTime(10_000);
    expect(player.now()).toBeCloseTo(1005, 3);
    player.resume();
    vi.advanceTimersByTime(500);
    expect(names()).toEqual(["a", "b"]);
  });

  it("stays paused when a person re-arms a robot in the pause", () => {
    const again = rearm("rover-01");
    const { player, names } = play([show(0, "a"), show(10, "b"), ask(20, again, "re-arm"), reply(21, again, "ready"), ask(30, RESUME, "resume")]);
    player.start();
    vi.advanceTimersByTime(500);
    player.pause();
    expect(player.accept("POST", "/api/gw/rover-01/rearm", {}).answer.name).toBe("ready");
    vi.advanceTimersByTime(10_000);
    expect(names()).toEqual(["a", "re-arm", "ready"]);
    expect(player.now()).toBeCloseTo(1005, 3);
  });

  it("does nothing after close", () => {
    const { player, names } = play(LINES);
    player.start();
    player.close();
    vi.advanceTimersByTime(60_000);
    expect(names()).toEqual([]);
    expect(player.accept("POST", "/api/exec/missions", {})).toBeNull();
  });
});

describe("what the person does", () => {
  it("takes the next line of the person also before its time, and plays what lies in between", () => {
    const { player, names } = play(LINES);
    player.start();
    vi.advanceTimersByTime(100);
    expect(player.accept("POST", "/api/exec/missions", {}).line.name).toBe("go");
    expect(names()).toEqual(["a", "b", "go", "gone"]);
  });

  it("says no to something that is not next in the script", () => {
    const { player, names } = play(LINES);
    player.start();
    vi.advanceTimersByTime(2000);
    expect(player.accept("POST", "/api/exec/mission/end", {})).toBeNull();
    expect(names()).toEqual(["a", "b"]);
    expect(player.waiting().name).toBe("go");
  });

  const STOPS = [
    ask(1, stop("mule-01")), ask(1, stop("rover-01")), ask(1, stop("drone-01")),
    reply(1, stop("mule-01"), "mule stops"), reply(1, stop("rover-01"), "rover stops"), reply(1, stop("drone-01"), "drone stops"),
    show(2, "suspended"),
    ask(3, rearm("rover-01")), reply(3, rearm("rover-01"), "rover ready"), ask(4, rearm("mule-01")), reply(4, rearm("mule-01"), "mule ready"),
    ask(5, RESUME), reply(5, RESUME, "goes on"),
  ];

  it("takes the three stops of STOP ALL in any order, each once", () => {
    const { player, names } = play(STOPS);
    player.start();
    for (const robot of ["drone-01", "rover-01", "mule-01"]) {
      expect(player.accept("POST", `/api/gw/${robot}/stop`, {}).answer.name).toBe(`${robot.split("-")[0]} stops`);
    }
    vi.advanceTimersByTime(1000);
    const seen = names();
    expect(new Set(seen).size).toBe(seen.length);
    expect(seen.at(-1)).toBe("suspended");
    expect(player.waiting().carrier).toBe(rearm("rover-01"));
  });

  it("takes the re-arms in any order, but not Resume before them", () => {
    const { player, waits } = play(STOPS);
    player.start();
    for (const robot of ["mule-01", "rover-01", "drone-01"]) player.accept("POST", `/api/gw/${robot}/stop`, {});
    vi.advanceTimersByTime(1000);
    expect(player.accept("POST", "/api/exec/mission/resume", {})).toBeNull();
    expect(player.accept("POST", "/api/gw/mule-01/rearm", {}).answer.name).toBe("mule ready");
    expect(player.accept("POST", "/api/gw/rover-01/rearm", {}).answer.name).toBe("rover ready");
    vi.advanceTimersByTime(1000);
    expect(waits.at(-1)).toBe(RESUME);
    expect(player.accept("POST", "/api/exec/mission/resume", {}).answer.name).toBe("goes on");
  });
});

describe("createPerson", () => {
  it("does lines until the state is there, and no line more", async () => {
    vi.useRealTimers();
    const lines = ["one", "two", "three"];
    let state = 0;
    const person = createPerson({
      waitingFor: () => lines[state] ?? null,
      state: () => state,
      async send(line) {
        expect(line).toBe(lines[state]);
        state += 1;
        person.look();
      },
    });
    await person.runTo((s) => s === 2);
    expect(state).toBe(2);
  });

  it("gives up after 5 seconds and says what did not come", async () => {
    const person = createPerson({ waitingFor: () => null, state: () => null, send: () => {} });
    const failed = expect(person.person()).rejects.toThrow("A line for a person did not come within 5 s.");
    await vi.advanceTimersByTimeAsync(5000);
    await failed;
  });
});
