// Tests the view math of the small map.
import { describe, expect, it } from "vitest";
import { clampScale, fitView, niceStep, placeLabels, scaleBar, toScreen, toWorld, zoomAt } from "./mapMath.js";

const size = { width: 800, height: 600 };

describe("steps and scale bar", () => {
  it("picks 1-2-5 steps", () => {
    expect([0.07, 0.1, 0.3, 0.9, 1.2, 4, 7, 30].map(niceStep)).toEqual([0.1, 0.1, 0.5, 1, 2, 5, 10, 50]);
  });

  it("sizes the scale bar near 100 px", () => {
    expect(scaleBar(50)).toEqual({ metres: 2, px: 100, label: "2 m" });
    expect(scaleBar(400)).toEqual({ metres: 0.2, px: 80, label: "20 cm" });
    expect(scaleBar(8)).toEqual({ metres: 10, px: 80, label: "10 m" });
    expect(scaleBar(30)).toEqual({ metres: 5, px: 150, label: "5 m" });
  });
});

describe("views", () => {
  it("maps world to screen with y up, and back", () => {
    const view = { cx: 2, cy: 1, scale: 100 };
    expect(toScreen(view, size, 2, 1)).toEqual([400, 300]);
    expect(toScreen(view, size, 3, 2)).toEqual([500, 200]);
    expect(toWorld(view, size, 500, 200)).toEqual([3, 2]);
  });

  it("zooms about the pointer and clamps the scale", () => {
    const view = zoomAt({ cx: 0, cy: 0, scale: 50 }, size, 600, 300, 2);
    expect(view.scale).toBe(100);
    expect(toWorld(view, size, 600, 300)).toEqual([4, 0]);
    expect(clampScale(1)).toBe(5);
    expect(clampScale(1000)).toBe(400);
  });

  it("fits the known points with a margin on every side", () => {
    const points = [{ x: 0, y: 0 }, { x: 10, y: 2 }, { x: 4, y: 5 }];
    const view = fitView(points, { width: 1000, height: 500 });
    expect([view.cx, view.cy]).toEqual([5, 2.5]);
    expect(view.scale).toBeCloseTo(80);
    for (const { x, y } of points) {
      const [sx, sy] = toScreen(view, { width: 1000, height: 500 }, x, y);
      expect(sx).toBeGreaterThanOrEqual(99.9);
      expect(sx).toBeLessThanOrEqual(900.1);
      expect(sy).toBeGreaterThanOrEqual(49.9);
      expect(sy).toBeLessThanOrEqual(450.1);
    }
  });

  it("shows 12 m when nothing is known and at least 4 m around one point", () => {
    expect(fitView([], size)).toEqual({ cx: 0, cy: 0, scale: 50 });
    expect(fitView([{ x: NaN, y: 1 }], size)).toEqual({ cx: 0, cy: 0, scale: 50 });
    expect(fitView([{ x: 1, y: 2 }], size)).toEqual({ cx: 1, cy: 2, scale: 120 });
  });
});

describe("where the names go", () => {
  const picture = { width: 400, height: 220 };
  const name = (x, y, width = 64, below = true) => ({ x, y, width, below });
  const UP = 11;
  const DOWN = 4;
  const covers = (a, wa, b, wb) => a.left < b.left + wb && b.left < a.left + wa && a.base - UP < b.base + DOWN && b.base - UP < a.base + DOWN;
  const noneCovered = (labels, places) => places.every((a, i) => places.every((b, j) => i >= j || !covers(a, labels[i].width, b, labels[j].width)));

  it("writes a name below or above its mark, as it likes, when it is alone", () => {
    expect(placeLabels([name(100, 100)], picture)).toEqual([{ left: 112, base: 122 }]);
    expect(placeLabels([name(100, 100, 64, false)], picture)).toEqual([{ left: 112, base: 90 }]);
    expect(placeLabels([], picture)).toEqual([]);
  });

  it("gives three names at one spot three places: below, above, further down, the first one first", () => {
    const labels = [name(200, 110), name(200, 110), name(200, 110, 72)];
    const places = placeLabels(labels, picture);
    expect(places.map((place) => place.base)).toEqual([132, 100, 148]);
    expect(noneCovered(labels, places)).toBe(true);
  });

  it("leaves names alone that do not touch", () => {
    expect(placeLabels([name(50, 100), name(250, 100), name(50, 150)], picture).map((place) => place.base)).toEqual([122, 122, 172]);
  });

  it("moves a name that would lie on one beside it", () => {
    const labels = [name(100, 100), name(130, 104)];
    const places = placeLabels(labels, picture);
    expect(places[0]).toEqual({ left: 112, base: 122 });
    expect(places[1].base).toBe(94);
    expect(noneCovered(labels, places)).toBe(true);
  });

  it("keeps a whole name inside the picture at every edge", () => {
    const [right, bottom, top, left] = placeLabels([name(390, 100), name(100, 215), name(250, 3, 64, false), name(0, 100)], picture);
    expect(right.left).toBe(400 - 64 - 6);
    expect(bottom.base).toBe(205);
    expect(top.base).toBe(25);
    expect(left.left).toBe(12);
  });

  it("does not pull the name of a thing outside the picture into it", () => {
    expect(placeLabels([name(450, 100), name(-80, 100)], picture).map((place) => place.left)).toEqual([462, -68]);
    expect(placeLabels([name(100, 300)], picture)).toEqual([{ left: 112, base: 322 }]);
  });

  it("still writes every name when no free place is left: at its first choice", () => {
    const labels = Array.from({ length: 12 }, () => name(200, 110));
    const places = placeLabels(labels, picture);
    expect(places).toHaveLength(12);
    expect(noneCovered(labels.slice(0, 8), places.slice(0, 8))).toBe(true);
    expect(places.at(-1)).toEqual({ left: 212, base: 132 });
  });
});
