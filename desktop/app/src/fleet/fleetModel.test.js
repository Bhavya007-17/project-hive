// @vitest-environment jsdom
// Tests the decisions of the Fleet tab: control words, re-arm, old values, questions, message rows, and the refusal list.
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { RequestError } from "../api/request.js";
import { noteServerTime } from "../api/time.js";
import { means, values } from "../api/words.js";
import { example, fleetStatus, missionStateAt } from "../testing/fixtures.js";
import {
  clearRefusals, fleetLine, isStale, modeText, noteRefusal, questionsByRobot, rearmState, useRefusals, valueRows,
} from "./fleetModel.js";

const rover = (change = {}) => fleetStatus({ "rover-01": change }).robots[0];
const by = (robot, value) => ({ ...robot, mode_by: { value, from: "gateway", seen_at: 1 } });

afterEach(clearRefusals);

describe("modeText", () => {
  it.each([
    [rover({ stop: "not_held", mode: "pilot" }), "Not held", "danger"],
    [rover({ stop: "stopping" }), "Stopping", "warn"],
    [rover({ stop: "confirmed", stop_cause: "stop_all" }), "Stopped: Stop all", "danger"],
    [rover({ stop: "holding", stop_cause: "link_lost" }), "Holding on the spot: Link lost", "warn"],
    [rover({ stop: "none", mode: "pilot" }), "Safety pilot has control", "warn"],
    [by(rover({ stop: "none", mode: "manual" }), "Kim"), "Driven by hand: Kim", "coral"],
    [rover({ stop: "none", mode: "manual" }), "Driven by hand: name not reported", "coral"],
    [by(rover({ stop: "none", mode: "manual" }), "unknown"), "Driven by hand: name not reported", "coral"],
    [rover({ stop: "none", mode: "test" }), "Calibration run", "coral"],
    [rover({ stop: "none", mode: "agent" }), "Agent", "live"],
    [rover({ stop: "none", mode: "unknown" }), "Unknown", "warn"],
    [rover({ stop: "none", mode: "dancing" }), "Unknown", "warn"],
  ])("case %#: %s", (status, text, tone) => {
    expect(modeText(status)).toMatchObject({ text, tone });
  });

  it("never shows a robot as working when nobody knows whether it is stopped", () => {
    expect(modeText(rover({ stop: "unknown", mode: "agent" }))).toMatchObject({ text: "Unknown", tone: "warn" });
    expect(modeText(null)).toMatchObject({ text: "Unknown", tone: "warn" });
  });

  it("has its own words for every stop state and every mode of the shared pages", () => {
    for (const { value } of values("gateway:stop_state")) {
      expect(modeText(rover({ stop: value })).text).not.toBe("Unknown");
    }
    for (const { value } of values("gateway:control_mode")) {
      expect(modeText(rover({ stop: "none", mode: value }))).toMatchObject({ title: means("gateway:control_mode", value) });
    }
  });

  it("says that a cause is unknown or was not sent", () => {
    expect(modeText(rover({ stop_cause: "unknown" })).text).toBe("Stopped: cause unknown");
    const { stop_cause, ...without } = rover();
    expect(stop_cause).toBeTruthy();
    expect(modeText(without).text).toBe("Stopped: cause not reported");
  });
});

describe("rearmState", () => {
  it("is offered only for a stopped robot", () => {
    expect(rearmState(rover({ stop: "none" }), "Sam").shown).toBe(false);
    expect(rearmState(null, "Sam").shown).toBe(false);
    expect(rearmState(rover(), "Sam")).toEqual({ shown: true, enabled: true, reasons: [] });
  });

  it("gives the words of each check that would refuse", () => {
    const status = { ...rover(), rearm_blocked: ["physical_stop_pressed", "clock_not_synced"] };
    expect(rearmState(status, "Sam")).toEqual({
      shown: true,
      enabled: false,
      reasons: [means("gateway:refusal", "physical_stop_pressed"), means("gateway:refusal", "clock_not_synced")],
    });
  });

  it("leaves a silent physical stop to the person who looks at the robot", () => {
    expect(rearmState({ ...rover({ e_stop: "unknown" }), rearm_blocked: ["physical_stop_unknown"] }, "Sam").enabled).toBe(true);
  });

  it("needs a name, a known stop and the number of the stop", () => {
    expect(rearmState(rover(), null).reasons).toEqual(["Type your name first."]);
    expect(rearmState(rover({ stop: "unknown" }), "Sam")).toMatchObject({ shown: true, enabled: false });
    expect(rearmState(rover({ latch_epoch: "unknown" }), "Sam")).toMatchObject({ shown: true, enabled: false });
  });
});

describe("the fleet as a whole", () => {
  it("counts the stopped robots, and the unknown ones apart from them", () => {
    expect(fleetLine(fleetStatus().robots)).toBe("3 robots, 3 stopped");
    expect(fleetLine(fleetStatus({ "rover-01": { stop: "none" }, "mule-01": { stop: "unknown" } }).robots)).toBe(
      "3 robots, 1 stopped, 1 unknown",
    );
    expect(fleetLine([rover({ stop: "none" })])).toBe("1 robot, 0 stopped");
  });

  it("does not count a robot as stopped before the proof", () => {
    const change = { "rover-01": { stop: "not_held" }, "mule-01": { stop: "stopping" }, "drone-01": { stop: "holding" } };
    expect(fleetLine(fleetStatus(change).robots)).toBe("3 robots, 1 stopped, 1 stopping, 1 not held");
  });

  it("the values are old when the service is down or silent for over 3 s", () => {
    const fleet = { sent_at: 100 };
    expect(isStale(fleet, { up: true }, 103)).toBe(false);
    expect(isStale(fleet, { up: true }, 103.1)).toBe(true);
    expect(isStale(fleet, { up: false }, 100)).toBe(true);
    expect(isStale(null, { up: null }, 100)).toBe(true);
  });
});

describe("questionsByRobot", () => {
  const mission = (kind) => {
    const hand_up = { ...example("executive", "hand_up--grasp-failed"), kind };
    return { ...missionStateAt(77), hand_ups: [{ attempt_id: "m1.r1.t5.a1", robot_id: "rover-01", hand_up }] };
  };

  it("gives the words of a question that waits for a person", () => {
    const state = mission("unsure");
    expect(questionsByRobot(state)).toEqual({ "rover-01": state.hand_ups[0].hand_up.words });
  });

  it("leaves out what needs no answer, and works without a mission", () => {
    expect(questionsByRobot(mission("awaiting_grant"))).toEqual({});
    expect(questionsByRobot(null)).toEqual({});
  });
});

describe("valueRows", () => {
  it("makes one row for each plain value, and keeps a list of numbers together", () => {
    expect(valueRows({ a: 1, pose: { x: 0.5, ok: false }, list: [1, 2], items: [{ id: "b" }], none: null, empty: {} })).toEqual([
      ["a", "1"],
      ["pose.x", "0.5"],
      ["pose.ok", "false"],
      ["list", "[1,2]"],
      ["items.0.id", "b"],
      ["none", "null"],
      ["empty", "{}"],
    ]);
  });

  it("shows a message that is one plain value", () => {
    expect(valueRows(23.9)).toEqual([["value", "23.9"]]);
  });
});

describe("the refusal list", () => {
  const refused = (code, text, body) => new RequestError({ kind: "refused", status: 409, service: "rover-01", code, words: text, body });

  beforeEach(() => noteServerTime(5000));

  it("is kept for each robot, newest first, with the time of the services", () => {
    const { result } = renderHook(() => useRefusals("rover-01"));
    expect(result.current).toEqual([]);
    act(() => noteRefusal("rover-01", refused("latched", "It is stopped.")));
    act(() => noteRefusal("mule-01", refused("wrong_mode", "Another mode.")));
    act(() => noteRefusal("rover-01", refused("button_locked", "Not tested.")));
    expect(result.current.map((entry) => entry.refused[0].code)).toEqual(["button_locked", "latched"]);
    expect(result.current[0].at).toBeCloseTo(5000, 0);
  });

  it("keeps every check that failed", () => {
    const body = example("gateway", "gateway_answer--refused");
    body.refused.push({ code: "robot_moving", text: "The rover still moves." });
    checkPage(body);
    const { result } = renderHook(() => useRefusals("rover-01"));
    act(() => noteRefusal("rover-01", refused("clock_not_synced", "both", body)));
    expect(result.current[0].refused).toEqual(body.refused);
  });

  it("keeps the newest 50", () => {
    const { result } = renderHook(() => useRefusals("rover-01"));
    act(() => {
      for (let i = 0; i < 60; i += 1) noteRefusal("rover-01", refused("latched", `press ${i}`));
    });
    expect(result.current).toHaveLength(50);
    expect(result.current[0].refused[0].text).toBe("press 59");
  });
});
