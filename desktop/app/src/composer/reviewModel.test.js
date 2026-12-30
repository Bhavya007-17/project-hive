// Tests the texts, margins, open questions and decisions of the review, against the shared pages.
import { describe, expect, it } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { example } from "../testing/fixtures.js";
import * as model from "./reviewModel.js";

const rover = example("package", "package--rover-01");
const bundle = example("onboarding", "review_bundle--rover");
const limit = (id) => rover.limits.find((entry) => entry.id === id);
const withItem = (item) => ({ ...bundle, questions: [{ item_id: "q9", kind: "conflict", asks: "Which one?", skills: [], ...item }] });
const source = { kind: "code_line", file: "a.py", lines: [1, 1] };

/** The page that api/composer.js sends for these fields. */
const page = ({ bundle: from, ...fields }) => ({
  schema: "hive.review_decision/v1",
  bundle_hash: from.bundle_hash,
  plan_hash: from.plan_hash,
  by: "Maya",
  ...fields,
});

describe("texts", () => {
  it("shows angles in degrees and other values in their unit", () => {
    expect(model.quantityText(0.3, "m/s")).toBe("0.3 m/s");
    expect(model.quantityText(Math.PI / 2, "rad")).toBe("90.0°");
    expect(model.quantityText(Math.PI, "rad/s")).toBe("180.0°/s");
    expect(model.quantityText(0.1, "1")).toBe("0.1");
    expect(model.quantityText(undefined, "rad/s")).toBe("not reported");
  });

  it("names the ends of a limit", () => {
    expect(model.limitText(limit("base.speed"))).toBe("at most 0.3 m/s");
    expect(model.limitText(limit("base.clearance"))).toBe("at least 0.05 m");
    expect(model.limitText(limit("gripper.width"))).toBe("0.056 m to 0.141 m");
    expect(model.limitText({ unit: "m" })).toBe("not reported");
  });

  it("shows every kind of fact value", () => {
    const text = (value, unit) => model.factText({ id: "base.thing", value, unit });
    expect(text(0.16, "m")).toBe("0.16 m");
    expect(text([0.056, 0.141], "m")).toBe("0.056, 0.141 m");
    expect(text([])).toBe("none");
    expect(text(true)).toBe("yes");
    expect(text(false)).toBe("no");
    expect(text(0)).toBe("0");
    expect(text("Unitree L2")).toBe("Unitree L2");
    expect(text(undefined)).toBe("not reported");
    expect(text([0.1, 0, 0.2, 0, 0, Math.PI], "m, rad")).toBe("0.1, 0, 0.2 m; 0.0°, 0.0°, 180.0°");
  });

  it("never shows a value whose name is on the hidden list", () => {
    for (const id of ["base.wifi_password", "radio.api-key", "net.PASSWORD"]) {
      expect(model.factText({ id, value: "hunter2" })).toBe("present");
    }
    expect(model.isHiddenName("base.wheelbase")).toBe(false);
  });

  it("lists only the caps a step has", () => {
    expect(model.stepCaps({ speed_mps: 0.1, max_distance_m: 0.3, max_time_s: 5 })).toBe("0.1 m/s, at most 0.3 m, at most 5 s");
    expect(model.stepCaps({ says: "Look at it." })).toBe("");
  });

  it("shortens a hash and says when there is none", () => {
    expect(model.shortHash("sha256:1e6ed65d77d6364eeaed")).toBe("1e6ed65d77d6");
    expect(model.shortHash(undefined)).toBe("not reported");
    expect(model.dateTime(undefined)).toBe("not reported");
    expect(model.dateTime(1805003000)).toMatch(/^2027-03-1\d \d\d:\d\d:\d\d$/);
  });

  it("knows which runs are over, and warns on a status it does not know", () => {
    expect(["done", "failed", "closed", "reviewing"].map((state) => model.isOver({ state }))).toEqual([true, true, true, false]);
    expect(model.factTone("confirmed")).toBe("live");
    expect(model.factTone("something_else")).toBe("warn");
  });
});

describe("margins", () => {
  it("reads a typed angle as degrees", () => {
    expect(model.typedValue("90", "rad")).toBeCloseTo(Math.PI / 2);
    expect(model.typedValue(" 0.15 ", "m/s")).toBe(0.15);
    expect(model.typedValue("", "m/s")).toBeNaN();
    expect(model.typedValue("1,000", "m/s")).toBeNaN();
    expect(model.typedUnit("rad/s")).toBe("degrees per second");
    expect(model.typedUnit("m")).toBe("m");
  });

  it("only makes a limit stricter", () => {
    const says = "Creep speed.";
    expect(model.marginProblem(limit("base.speed"), { value: 0.15, says })).toBeNull();
    expect(model.marginProblem(limit("base.speed"), { value: 0.3, says })).toBe("The value must be lower than 0.3 m/s.");
    expect(model.marginProblem(limit("base.speed"), { value: -1, says })).toBe("The value cannot be below zero.");
    expect(model.marginProblem(limit("base.clearance"), { value: 0.1, says })).toBeNull();
    expect(model.marginProblem(limit("base.clearance"), { value: 0.05, says })).toBe("The value must be higher than 0.05 m.");
    expect(model.marginProblem(limit("base.speed"), { value: NaN, says })).toBe("Type a number.");
    expect(model.marginProblem(limit("base.speed"), { value: 0.1, says: " " })).toBe("Say why.");
    expect(model.marginProblem({ quantity: "joint_position", max: 1, unit: "rad" }, { value: -0.5, says })).toBeNull();
  });

  it("takes no margin on a limit with two ends", () => {
    expect(model.takesMargin(limit("gripper.width"))).toBe(false);
    expect(model.marginProblem(limit("gripper.width"), { value: 0.12, says: "x" })).toMatch(/two ends/);
  });
});

describe("questions", () => {
  it("offers choose only with choices and opt_in only for a converter", () => {
    const plain = model.answersFor(bundle.questions[0]);
    expect(plain).toContain("confirm");
    expect(plain).not.toContain("choose");
    expect(plain).not.toContain("opt_in");
    expect(model.answersFor({ kind: "conflict", choices: [{ choice: "a" }] })).toContain("choose");
    expect(model.answersFor({ kind: "glue" })).toContain("opt_in");
  });

  it("counts the questions without an answer", () => {
    expect(model.openItems(bundle)).toHaveLength(1);
    expect(model.openItems(bundle, { q1: { answer: "confirm" } })).toHaveLength(0);
  });

  it("finds the pane with the thing a question is about", () => {
    const pane = (about, kind = "conflict") => model.paneOf({ kind, about }, rover);
    expect(pane("base.wheelbase")).toBe("facts");
    expect(pane("base.speed")).toBe("limits");
    expect(pane("skill_timeouts")).toBe("gaps");
    expect(pane("nowhere.at_all")).toBeNull();
    expect(pane(undefined)).toBeNull();
    expect(pane(undefined, "body_prompt")).toBe(rover.body_prompt ? "skills" : null);
    expect(model.paneOf({ kind: "conflict", about: "base.speed" }, null)).toBeNull();
  });
});

describe("reviewDecision", () => {
  const margins = [{ limit_id: "base.speed", value: 0.15, unit: "m/s", says: " Slow at first. " }];

  it("sends answers and margins as a valid page", () => {
    const sent = page(model.reviewDecision({ bundle, answers: { q1: { answer: "confirm" } }, margins, verdict: "change" }));
    checkPage(sent);
    expect(sent.answers).toEqual([{ item_id: "q1", answer: "confirm" }]);
    expect(sent.margins[0].says).toBe("Slow at first.");
  });

  it("leaves out the list that is empty", () => {
    const sent = model.reviewDecision({ bundle, margins, verdict: "change" });
    expect(sent).not.toHaveProperty("answers");
    expect(model.reviewDecision({ bundle, answers: { q1: { answer: "confirm" } }, verdict: "change" })).not.toHaveProperty("margins");
  });

  it("sends the picked value of a conflict", () => {
    const asked = withItem({ choices: [{ choice: "a", says: "0.3", source }] });
    const decide = (answer) => model.reviewDecision({ bundle: asked, answers: { q9: answer }, verdict: "change" });
    expect(decide({ answer: "choose", choice: "a" }).answers).toEqual([{ item_id: "q9", answer: "choose", choice: "a" }]);
    expect(() => decide({ answer: "choose", choice: "b" })).toThrow("Pick one of the values");
  });

  it("refuses what the person cannot send", () => {
    const decide = (fields) => () => model.reviewDecision({ bundle, ...fields });
    expect(decide({ verdict: "change" })).toThrow("Answer a question or state a margin first.");
    expect(decide({ verdict: "change", answers: { q7: { answer: "confirm" } } })).toThrow("not in this version");
    expect(decide({ verdict: "change", answers: { q1: { answer: "opt_in" } } })).toThrow("does not answer this question");
    expect(decide({ verdict: "approve" })).toThrow("Answer the open questions first.");
    expect(decide({ verdict: "approve", bundle: { ...bundle, questions: [] }, margins })).toThrow("Send your answers first.");
    expect(decide({ verdict: "reject", says: " " })).toThrow("Say why");
    expect(decide({ verdict: "later" })).toThrow('"later" is not a decision');
  });

  it("approves and rejects with a valid page", () => {
    const clean = { ...bundle, questions: [] };
    const approve = page(model.reviewDecision({ bundle: clean, verdict: "approve" }));
    const reject = page(model.reviewDecision({ bundle, verdict: "reject", says: " Wrong robot. " }));
    checkPage(approve);
    checkPage(reject);
    expect(reject.says).toBe("Wrong robot.");
  });
});
