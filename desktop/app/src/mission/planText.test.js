// Tests the sentences for checks, rights, planned extra looks and places.
import { describe, expect, it } from "vitest";
import { values } from "../api/words.js";
import { caseLines, missionPlan } from "../testing/fixtures.js";
import { checkWords, needsWords, placeWords, skippedWords } from "./planText.js";

const RED = [{ pred: "color", args: ["target", "red"] }];
const say = (pred, args, more = {}) => checkWords({ pred, args, ...more }, RED);

const SAMPLE = {
  zone: "home_base",
  margin: "M-at-tol",
  robot: "rover-01",
  pose_ref: "home_base",
  part: "rover-01/arm",
  sensor: "wrist_camera",
  target: "target",
  object: "box_17",
  color_word: "red",
  class_word: "box",
  gripper: "rover-01/gripper",
  surface: "mule-01/deck",
  entity: "mule-01",
  region: "landing_pad",
  rules_id: "arena-rules@3",
  mission: "m12",
};

describe("checkWords", () => {
  it.each(values("executive:check").map((entry) => [entry.value, entry]))("has a sentence for %s and for its opposite", (pred, entry) => {
    const args = (entry.args ?? []).map((kind) => SAMPLE[kind.split(/[ :]/)[0]]);
    expect(args.every(Boolean)).toBe(true);
    const yes = say(pred, args);
    const no = say(pred, args, { negate: true });
    expect(no).not.toBe(yes);
    for (const text of [yes, no]) {
      expect(text).not.toMatch(/{|}|M-|home_base|landing_pad|not reported|undefined/);
      expect(text).not.toContain(entry.label ? `${entry.label}:` : "\u0000");
    }
  });

  it("names the target by the color the goal asks for", () => {
    expect(say("on", ["target", "mule-01/deck"])).toBe("The red box is on the deck of mule-01");
    expect(checkWords({ pred: "on", args: ["target", "mule-01/deck"] })).toBe("The target is on the deck of mule-01");
  });

  it("names a part of a robot in plain words", () => {
    expect(say("empty", ["mule-01/deck"])).toBe("Nothing is at the deck of mule-01");
    expect(say("docked", ["mule-01/deck", "rover-01", "M-deck-gap"])).toMatch(/^The deck of mule-01 is beside rover-01, with a gap of /);
  });

  it("does not say that the red box is red", () => {
    expect(say("color", ["target", "red"])).toBe("The target is red");
  });

  it("keeps the spelling of an id at the start of a sentence", () => {
    expect(say("held_by", ["box_17", "rover-01/gripper"])).toBe("box_17 is held by the gripper of rover-01");
  });

  it("does not present a place that nobody has chosen as known", () => {
    expect(say("at", ["rover-01", "{pose}", "M-at-tol"])).toContain("rover-01 stands at the chosen place, within ");
  });

  it("writes a range, an angle and a share with their units", () => {
    expect(say("docked", ["rover-01", "mule-01", "M-deck-gap"])).toContain("a gap of 0.05 to 0.095 m");
    expect(say("pose_known", ["rover-01", "M-sigma-pose", "M-sigma-yaw"])).toMatch(/within .+ m and .+°/);
  });

  it("shows the id of a margin the list does not have", () => {
    expect(say("located", ["target", "M-not-there"])).toContain("within M-not-there");
  });

  it("falls back to the bare name and the values for an unknown check", () => {
    const text = say("glows", ["box_17"]);
    expect(text).toContain("Glows");
    expect(text).toContain("box_17");
  });

  it("names what may stand in a zone that must be clear", () => {
    expect(say("clear", ["home_base"])).toBe("Home base is clear");
    expect(say("clear", ["home_base", "mule-01", "rover-01"])).toBe("Home base is clear apart from mule-01, rover-01");
  });

  it("leaves no code words in any check of the mission plan and of the repaired plans", () => {
    const plans = [missionPlan()];
    for (const id of ["grip-fails", "box-not-on-deck", "battery-low"]) {
      for (const line of caseLines(id)) if (line.body?.event === "plan_proposed") plans.push(line.body.message);
    }
    expect(plans.length).toBeGreaterThan(3);
    for (const plan of plans) {
      const checks = [...plan.goal_checks, ...plan.tasks.flatMap((task) => [...(task.pre ?? []), ...(task.hold ?? []), ...task.success])];
      for (const check of checks) expect(checkWords(check, plan.goal_checks)).not.toMatch(/[{}]|M-|not reported|last_spot|home_base|-\d\d\//);
    }
  });
});

describe("the lines of a task", () => {
  it("names the rights a task needs", () => {
    expect(needsWords({ needs: ["motion"] })).toBe("Needs the right to move.");
    expect(needsWords({ needs: ["motion", "mule_deck"] })).toBe("Needs the right to move and the deck.");
    expect(needsWords({ needs: [] })).toBe("");
  });

  it("says when a task is skipped", () => {
    expect(skippedWords({ only_if_unproven: "t3" })).toBe("Only if T3 is not proved.");
    expect(skippedWords({})).toBe("");
  });

  it("says where a move goes", () => {
    const to = (pose) => placeWords({ success: [{ pred: "at", args: ["mule-01", pose, "M-at-tol"] }] });
    expect(to("{pose}")).toBe("Place chosen when the task starts.");
    expect(to("home_base.slot_mule")).toBe("Goes to home base, slot mule.");
    expect(placeWords({ success: [{ pred: "still", args: ["mule-01"] }] })).toBe("");
  });
});
