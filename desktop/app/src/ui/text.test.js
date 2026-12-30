// Tests the text helpers: times, ages, durations, numbers, angles and task names.
import { describe, expect, it } from "vitest";
import { ago, clock, degrees, duration, number, partWords, taskName, taskNames } from "./text.js";

describe("clock", () => {
  it("writes local HH:MM:SS", () => {
    const at = new Date(2026, 11, 25, 9, 5, 7).getTime() / 1000;
    expect(clock(at)).toBe("09:05:07");
  });
  it("is empty when the time is missing", () => {
    expect(clock(undefined)).toBe("");
    expect(clock(null)).toBe("");
    expect(clock(Number.NaN)).toBe("");
  });
});

describe("ago", () => {
  const now = 1000;
  it.each([
    [999.5, "just now"],
    [1000, "just now"],
    [998, "2 s ago"],
    [988, "12 s ago"],
    [940, "1 min ago"],
    [760, "4 min ago"],
    [-9800, "3 h ago"],
  ])("at %s says %s", (at, text) => {
    expect(ago(at, now)).toBe(text);
  });
  it("never goes below zero", () => {
    expect(ago(1005, 1000)).toBe("just now");
  });
  it("is empty without a time", () => {
    expect(ago(undefined, 1000)).toBe("");
  });
});

describe("duration", () => {
  it.each([
    [0, "0 s"],
    [45, "45 s"],
    [59.6, "1 min"],
    [190, "3 min 10 s"],
    [300, "5 min"],
    [3720, "1 h 2 min"],
    [7200, "2 h"],
  ])("%s s is %s", (s, text) => expect(duration(s)).toBe(text));
  it("says not reported for a missing or negative value", () => {
    expect(duration(undefined)).toBe("not reported");
    expect(duration(-1)).toBe("not reported");
    expect(duration(Number.NaN)).toBe("not reported");
  });
});

describe("degrees", () => {
  it("shows radians as degrees with one decimal", () => {
    expect(degrees(Math.PI / 2)).toBe("90.0°");
    expect(degrees(0.2094395)).toBe("12.0°");
    expect(degrees(-Math.PI)).toBe("-180.0°");
  });
  it("shows no minus sign for zero", () => {
    expect(degrees(-0)).toBe("0.0°");
    expect(degrees(-0.0000001)).toBe("0.0°");
  });
  it("says not reported without a value", () => {
    expect(degrees(undefined)).toBe("not reported");
  });
});

describe("number", () => {
  it("drops trailing zeros", () => {
    expect(number(0.65, "m")).toBe("0.65 m");
    expect(number(1, "m")).toBe("1 m");
    expect(number(1.5, "m/s", 3)).toBe("1.5 m/s");
    expect(number(2.3456)).toBe("2.35");
    expect(number(12, "", 0)).toBe("12");
  });
  it("shows no minus sign for zero", () => {
    expect(number(-0.001, "m")).toBe("0 m");
  });
  it("says not reported without a number", () => {
    expect(number(undefined, "m")).toBe("not reported");
    expect(number("3", "m")).toBe("not reported");
  });
});

describe("a part of a robot", () => {
  it("is written in plain words inside a sentence", () => {
    expect(partWords("mule-01/deck")).toBe("the deck of mule-01");
    expect(partWords("rover-01/gripper")).toBe("the gripper of rover-01");
    expect(partWords("rover-01/wrist_camera")).toBe("the wrist camera of rover-01");
  });
  it("leaves every other id as it is", () => {
    expect(partWords("box_17")).toBe("box_17");
    expect(partWords("home_base")).toBe("home_base");
    expect(partWords("/rover_01/wrist")).toBe("/rover_01/wrist");
    expect(partWords("a/b/c")).toBe("a/b/c");
    expect(partWords(undefined)).toBe("");
  });
});

describe("task names", () => {
  it("writes one name", () => {
    expect(taskName("t3")).toBe("T3");
    expect(taskName(undefined)).toBe("");
  });
  it("collapses runs of three or more, sorts by number and drops doubles", () => {
    expect(taskNames(["t7", "t1", "t2", "t3"])).toBe("T1 to T3, T7");
    expect(taskNames(["t1", "t2"])).toBe("T1, T2");
    expect(taskNames(["t10", "t2", "t2", "t9", "t11"])).toBe("T2, T9 to T11");
    expect(taskNames([])).toBe("");
    expect(taskNames()).toBe("");
  });
});
