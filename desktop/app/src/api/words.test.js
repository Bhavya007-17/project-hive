// Tests the words of the closed lists: every list exists, every use in src/ names a real list, unknown values are marked.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { label, margin, means, values, word } from "./words.js";

const src = fileURLToPath(new URL("..", import.meta.url));

function sources(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) return sources(full);
    return /\.(js|jsx)$/.test(entry.name) && !/\.test\./.test(entry.name) ? [full] : [];
  });
}

describe("word", () => {
  it("returns the entry with its meaning", () => {
    const w = word("executive:attempt_state", "working");
    expect(w.known).toBe(true);
    expect(w.value).toBe("working");
    expect(w.means.length).toBeGreaterThan(5);
    expect(Array.isArray(w.next)).toBe(true);
  });

  it("marks a value that is not in the list, without throwing", () => {
    const w = word("executive:attempt_state", "teleporting");
    expect(w.known).toBe(false);
    expect(w.value).toBe("teleporting");
    expect(w.means).toBe(`"teleporting" is not in this app's list. The app may be older than the service.`);
  });

  it("throws for a list that does not exist, because that is a bug", () => {
    expect(() => word("executive:nothing", "x")).toThrow(/does not exist/);
    expect(() => word("nobody:task_state", "x")).toThrow(/does not exist/);
  });

  it("reads the lists of all five owners", () => {
    expect(word("gateway:clock_state", "sim").known).toBe(true);
    expect(word("onboarding:run_state", "calibrating").known).toBe(true);
    expect(word("package:skill_state", values("package:skill_state")[0].value).known).toBe(true);
    expect(word("perception:belief_state", values("perception:belief_state")[0].value).known).toBe(true);
  });
});

describe("means", () => {
  it("is the meaning of the entry", () => {
    expect(means("gateway:clock_state", "sim")).toBe(word("gateway:clock_state", "sim").means);
    expect(means("gateway:clock_state", "sim")).toMatch(/simulated/i);
  });
});

describe("label", () => {
  it("writes short names the way people write them", () => {
    expect(label("package:stream_kind", "lidar_3d")).toBe("LiDAR 3D");
    expect(label("onboarding:input_kind", "urdf")).toBe("URDF");
  });

  it("turns list values into short chip text", () => {
    expect(label("executive:mission_state", "awaiting_approval")).toBe("Awaiting approval");
    expect(label("executive:reason_code", "PATH_BLOCKED")).toBe("Path blocked");
    expect(label("gateway:clock_state", "sim")).toBe("Sim");
  });

  it("says not reported when there is no value", () => {
    expect(label("executive:mission_state", undefined)).toBe("not reported");
    expect(label("executive:mission_state", null)).toBe("not reported");
  });

  it("still words a value that is not in the list", () => {
    expect(label("executive:mission_state", "half_way")).toBe("Half way");
  });
});

describe("values", () => {
  it("keeps the order of the file", () => {
    const names = values("executive:attempt_state").map((e) => e.value);
    expect(names.slice(0, 3)).toEqual(["submitted", "rejected", "working"]);
    expect(new Set(names).size).toBe(names.length);
  });
});

describe("margin", () => {
  it("gives the id, meaning, unit and start value", () => {
    const m = margin("M-reconnect");
    expect(m.id).toBe("M-reconnect");
    expect(m.unit).toBe("s");
    expect(typeof m.start).toBe("number");
    expect(m.means.length).toBeGreaterThan(5);
  });

  it("throws for an unknown margin", () => {
    expect(() => margin("M-nothing")).toThrow(/does not exist/);
  });
});

describe("the lists named in the app", () => {
  it("all exist", () => {
    const pattern = /["'`]((?:executive|gateway|onboarding|package|perception):[a-z_]+)["'`]/g;
    const used = new Set();
    for (const file of sources(src)) {
      for (const match of fs.readFileSync(file, "utf8").matchAll(pattern)) used.add(match[1]);
    }
    expect(used.size).toBeGreaterThan(0);
    for (const list of used) expect(() => values(list), list).not.toThrow();
  });
});
