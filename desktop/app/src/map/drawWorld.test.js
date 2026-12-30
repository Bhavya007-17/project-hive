// Tests what the small map draws: which marks, where, with which look. A recording context stands in for the canvas.
import { describe, expect, it } from "vitest";
import { applyChange, applyObservation, emptyWorld } from "../api/worldState.js";
import { missionLines } from "../testing/fixtures.js";
import { drawWorld, markAt, worldMarks } from "./drawWorld.js";

const size = { width: 400, height: 300 };
const view = { cx: 0, cy: 0, scale: 50 };
const COLORS = ["ground", "grid", "ink", "muted", "faint", "live", "warn", "predicted", "chosen"];
const colors = { ...Object.fromEntries(COLORS.map((name) => [name, name])), font: "13px monospace" };

/* Keeps every call with the style that was set at that moment. */
function recorder() {
  const calls = [];
  const state = { dash: [] };
  const style = () => ({ stroke: state.strokeStyle, fill: state.fillStyle, dash: state.dash, width: state.lineWidth, alpha: state.globalAlpha });
  const ctx = new Proxy(state, {
    get: (_, name) => (name in state && name !== "dash" ? state[name] : (...args) => {
      if (name === "setLineDash") state.dash = args[0];
      if (name === "restore") state.dash = [];
      calls.push({ name, args, ...style() });
      return name === "measureText" ? { width: 8 * args[0].length } : undefined;
    }),
  });
  return { ctx, calls, texts: () => calls.filter((c) => c.name === "fillText").map((c) => c.args[0]) };
}

function draw(world, chosen) {
  const record = recorder();
  drawWorld(record.ctx, { world, view, size, colors, chosen });
  return record;
}

const at = (x_m, y_m, more = {}) => ({ value: { x_m, y_m, ...more }, state: "observed", capturedAt: 100 });
const thing = (name, facts, relations = {}) => ({ name, facts, relations });
const world = (parts) => ({ ...emptyWorld, ...parts });

function missionWorld(n) {
  return missionLines().filter((line) => line.n <= n).reduce((w, line) => {
    if (line.schema === "hive.observation/v1") return applyObservation(w, line.body);
    return line.carrier === "/hive/world/changes" ? applyChange(w, line.body) : w;
  }, emptyWorld);
}

describe("worldMarks", () => {
  it("puts a carried box beside its carrier, not at the place where it was before", () => {
    const marks = worldMarks(missionWorld(277));
    expect(marks.some((mark) => mark.name === "box_17")).toBe(false);
    expect(marks.find((mark) => mark.name === "mule-01").riders).toEqual(["box_17"]);
  });

  it("draws nothing for a thing whose place is not known now", () => {
    const pose = at(1, 1);
    const lost = thing("box_1", { pose, presence: { value: "not_at_last_location", state: null, capturedAt: 200 } });
    const carried = thing("box_2", { pose }, { "on:mule-01/deck": { value: "mule-01/deck", state: null, capturedAt: 200 } });
    const nowhere = thing("box_3", { color: { value: "red", state: "observed", capturedAt: 1 } });
    const marks = worldMarks(world({ objects: { box_1: lost, box_2: carried, box_3: nowhere } }));
    expect(marks.map((mark) => mark.name)).toEqual(["home_base"]);
  });

  it("names a box in the home base there, and keeps its own place when that is as new", () => {
    const inHome = { "in:home_base": { value: "home_base", state: "observed", capturedAt: 100 } };
    const old = thing("box_1", { pose: { ...at(3, 1), capturedAt: 50 } }, inHome);
    const fresh = thing("box_2", { pose: at(0.2, 0.1) }, inHome);
    const marks = worldMarks(world({ objects: { box_1: old, box_2: fresh } }));
    expect(marks.find((mark) => mark.name === "home_base").riders).toEqual(["box_1"]);
    expect(marks.find((mark) => mark.name === "box_2")).toMatchObject({ x: 0.2, y: 0.1 });
  });
});

describe("a robot in the home base", () => {
  it("keeps its own mark and what it carries", () => {
    const mule = thing("mule-01", { pose: at(0.3, 0.2) }, { "in:home_base": { value: "home_base", state: "observed", capturedAt: 200 } });
    const box = thing("box_1", {}, { "on:mule-01/deck": { value: "mule-01/deck", state: "observed", capturedAt: 200 } });
    const mark = worldMarks(world({ robots: { "mule-01": mule }, objects: { box_1: box } })).find((m) => m.name === "mule-01");
    expect(mark).toMatchObject({ x: 0.3, y: 0.2, riders: ["box_1"] });
  });
});

describe("markAt", () => {
  const marks = worldMarks(world({ objects: { box_1: thing("box_1", { pose: at(1, 1) }), box_2: thing("box_2", { pose: at(1.4, 1) }) } }));

  it("takes the nearest thing under the pointer", () => {
    expect(markAt(marks, view, size, 252, 100)).toBe("box_1");
    expect(markAt(marks, view, size, 265, 100)).toBe("box_2");
  });

  it("takes nothing on empty floor or on the home base", () => {
    expect(markAt(marks, view, size, 10, 10)).toBeNull();
    expect(markAt(marks, view, size, 200, 150)).toBeNull();
  });
});

describe("drawWorld", () => {
  it("draws the grid, the axes with x forward and y left, and the scale bar", () => {
    const { calls, texts } = draw(emptyWorld);
    expect(calls.find((c) => c.name === "fillRect").args).toEqual([0, 0, 400, 300]);
    expect(calls.some((c) => c.name === "stroke" && c.stroke === "grid")).toBe(true);
    expect(texts()).toEqual(["x", "y", "home base", "2 m"]);
    const ends = calls.filter((c) => c.name === "lineTo" && c.stroke === "muted").map((c) => c.args);
    expect(ends).toContainEqual([225, 150]);
    expect(ends).toContainEqual([200, 125]);
  });

  it.each([
    ["observed", "live", []],
    ["predicted", "predicted", [6, 4]],
    ["stale", "faint", []],
    ["contested", "warn", []],
    ["declared", "ink", []],
    [null, "faint", [2, 3]],
  ])("draws a box that is %s in its own look", (state, stroke, dash) => {
    const box = thing("box_1", { pose: { ...at(1, 1), state }, size: { value: { length_m: 0.4 }, state, capturedAt: 1 } });
    const { calls } = draw(world({ objects: { box_1: box } }));
    const rect = calls.findIndex((c) => c.name === "rect");
    expect(calls[rect].args).toEqual([-10, -10, 20, 20]);
    expect(calls.slice(rect).find((c) => c.name === "stroke")).toMatchObject({ stroke, dash });
  });

  it("draws an arrow for a robot with a heading and a circle for one without", () => {
    const arrow = draw(world({ robots: { "rover-01": thing("rover-01", { pose: at(1, 1, { yaw_rad: 0.5 }) }) } })).calls;
    expect(arrow.find((c) => c.name === "translate").args).toEqual([250, 100]);
    expect(arrow.find((c) => c.name === "rotate").args).toEqual([-0.5]);
    expect(arrow.some((c) => c.name === "closePath")).toBe(true);
    const circle = draw(world({ robots: { "mule-01": thing("mule-01", { pose: at(1, 1) }) } })).calls;
    expect(circle.some((c) => c.name === "closePath")).toBe(false);
    expect(circle.some((c) => c.name === "arc" && c.args[2] === 9)).toBe(true);
  });

  it("names the color, the riders and the parts only where they help", () => {
    const mission = draw(missionWorld(277)).texts();
    expect(mission).toContain("mule-01 with box_17 (predicted)");
    expect(draw(missionWorld(260)).texts()).toContain("mule-01 with box_17");
    expect(mission.some((words) => words.startsWith("mule-01/deck"))).toBe(false);
    const color = { value: "not_red", state: "observed", capturedAt: 1 };
    expect(draw(world({ objects: { box_1: thing("box_1", { pose: at(1, 1), color }) } })).texts()).toContain("box_1, not red");
  });

  it("keeps a whole label inside the picture, but not the label of a thing outside it", () => {
    const boxes = { box_17: thing("box_17", { pose: at(3.8, 1) }), box_18: thing("box_18", { pose: at(5, 1) }) };
    const { calls } = draw(world({ objects: boxes }));
    const left = (words) => calls.find((c) => c.name === "fillText" && c.args[0] === words).args[1];
    expect(left("box_17")).toBe(400 - 6 * 8 - 6);
    expect(left("box_18")).toBe(462);
  });

  describe("names that would lie on each other", () => {
    const written = (record) => record.calls.filter((c) => c.name === "fillText").map(({ args: [words, left, base] }) => ({ words, left, base }));
    const covers = (a, b) =>
      a.left < b.left + 8 * b.words.length && b.left < a.left + 8 * a.words.length && a.base - 11 < b.base + 4 && b.base - 11 < a.base + 4;
    const names = (record) => written(record).filter(({ words }) => !["x", "y", "2 m"].includes(words));
    const clash = (record) => names(record).flatMap((a, i, all) => all.slice(i + 1).filter((b) => covers(a, b)).map((b) => `${a.words} / ${b.words}`));
    const base = (record, words) => written(record).find((entry) => entry.words === words).base;
    const robot = (name, x, y) => [name, thing(name, { pose: at(x, y) })];
    const start = world({ robots: Object.fromEntries([robot("rover-01", 0.1, 0), robot("mule-01", -0.1, 0.05), robot("drone-01", 0, -0.1)]) });

    it("writes the rover and the home base apart when the rover stands on it, as at the start of the mission", () => {
      const record = draw(missionWorld(40));
      expect(record.texts()).toEqual(expect.arrayContaining(["rover-01", "home base"]));
      expect(clash(record)).toEqual([]);
      expect(base(record, "rover-01")).toBe(150 + 22);
    });

    it("writes three robots at the home base and the home base itself apart, all inside the picture", () => {
      const record = draw(start);
      expect(names(record).map(({ words }) => words).sort()).toEqual(["drone-01", "home base", "mule-01", "rover-01"]);
      expect(clash(record)).toEqual([]);
      for (const { words, left, base: line } of names(record)) {
        expect(left).toBeGreaterThanOrEqual(0);
        expect(left + 8 * words.length).toBeLessThanOrEqual(size.width);
        expect(line - 11).toBeGreaterThanOrEqual(0);
        expect(line + 4).toBeLessThanOrEqual(size.height);
      }
    });

    it("lets the chosen thing choose first, then the robots", () => {
      const box = { box_1: thing("box_1", { pose: at(0.1, 0) }) };
      const plain = draw(world({ ...start, objects: box }));
      expect(base(plain, "rover-01")).toBe(150 + 22);
      expect(clash(plain)).toEqual([]);
      const chosen = draw(world({ ...start, objects: box }), "mule-01");
      expect(base(chosen, "mule-01")).toBe(147.5 + 22);
      expect(clash(chosen)).toEqual([]);
    });
  });

  it("rings the chosen thing, or the robot that carries it", () => {
    const rings = (record) => record.calls.filter((c) => c.name === "stroke" && c.stroke === "chosen").length;
    expect(rings(draw(missionWorld(277)))).toBe(0);
    expect(rings(draw(missionWorld(277), "box_17"))).toBe(1);
    expect(draw(missionWorld(277), "mule-01/deck").texts()).toContain("mule-01/deck");
  });
});
