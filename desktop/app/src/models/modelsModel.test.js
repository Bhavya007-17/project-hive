// Tests the rules of the Models page against the lists and the page hive.model_slot/v1.
import fs from "node:fs";
import { describe, expect, it } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { values } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import * as model from "./modelsModel.js";

const { formFrom, formProblem, groupSlots, lockReason, placesFor, slotBody } = model;
const decide = () => example("executive", "model_slot--decide");
const google = () => example("executive", "model_slot--google-with-consent");
const JOBS = values("executive:model_job").map((entry) => entry.value);

describe("groupSlots", () => {
  it("shows every job of the list exactly once, also without any model", () => {
    const groups = groupSlots([]);
    expect(groups.flatMap((group) => group.jobs).sort()).toEqual([...JOBS].sort());
    expect(groups.map((group) => group.title)).not.toContain("Other");
  });

  it("puts each slot into the group of its job", () => {
    const groups = groupSlots([decide(), example("executive", "model_slot--drone-thinks-less"), google()]);
    expect(groups.find((group) => group.title === "Robot brain").slots.map((slot) => slot.robot_id)).toEqual([undefined, "drone-01"]);
    expect(groups.find((group) => group.title === "Perception").slots).toHaveLength(1);
    expect(groups.find((group) => group.title === "Planner").slots).toEqual([]);
  });

  it("puts a job that is in no group last, under Other", () => {
    const last = groupSlots([{ ...decide(), job: "sing" }]).at(-1);
    expect(last).toMatchObject({ title: "Other", jobs: ["sing"], slots: [{ job: "sing" }] });
  });
});

it("lockReason lets models change only without a mission, after it or while it is suspended", () => {
  expect(lockReason(null)).toBeNull();
  expect(lockReason(example("executive", "mission_state--nothing-yet"))).toBeNull();
  for (const { value: state } of values("executive:mission_state")) {
    const reason = lockReason({ state });
    if (["ended", "suspended"].includes(state)) expect(reason).toBeNull();
    else expect(reason).toMatch(/A mission is open/);
  }
});

it("placesFor offers the desktop exactly where the page allows it", () => {
  for (const job of JOBS) {
    const slot = { ...google(), job, runs_on: "desktop" };
    let allowed = true;
    try {
      checkPage(slot);
    } catch {
      allowed = false;
    }
    expect([job, placesFor(job).includes("desktop")]).toEqual([job, allowed]);
    expect(placesFor(job)).toEqual(expect.arrayContaining(["campus", "cloud"]));
  }
});

describe("slotBody", () => {
  it("fits the page and leaves out what only an answer carries", () => {
    const body = slotBody(formFrom("decide", decide()), "Kim");
    checkPage(body);
    const { key_present: _key, last_check: _check, ...rest } = decide();
    expect(body).toEqual({ ...rest, chosen_by: "Kim" });
  });

  it("trims the text and leaves empty fields out", () => {
    const form = { ...formFrom("planner"), model_id: " m1 ", endpoint: " https://a.b/v1 ", runs_on: "campus", thinking: "  " };
    const body = slotBody(form, "Kim");
    checkPage(body);
    expect(body).toEqual({
      schema: "hive.model_slot/v1", job: "planner", model_id: "m1", endpoint: "https://a.b/v1", runs_on: "campus", chosen_by: "Kim",
    });
  });

  it("carries the robot, the last day and the consent", () => {
    const robot = slotBody({ ...formFrom("decide", decide(), "drone-01"), ends_on: "2027-01-14" }, "Kim");
    checkPage(robot);
    expect(robot).toMatchObject({ robot_id: "drone-01", ends_on: "2027-01-14" });
    const perception = slotBody(formFrom("cloud_perception", google()), "Kim");
    checkPage(perception);
    expect(perception.consent).toEqual(google().consent);
  });
});

it("formProblem names the first thing that is missing", () => {
  const good = formFrom("decide", decide());
  expect(formProblem(good)).toBeNull();
  expect(formProblem({ ...good, model_id: " " })).toMatch(/name of the model/);
  for (const endpoint of ["", "arc.vt.edu", "https://a b"]) expect(formProblem({ ...good, endpoint })).toMatch(/address/);
  expect(formProblem({ ...good, runs_on: "" })).toMatch(/where the model runs/);
  expect(formProblem({ ...good, runs_on: "desktop" })).toMatch(/where the model runs/);
  expect(formProblem(formFrom("cloud_perception", { ...google(), consent: undefined }))).toMatch(/agree/);
});

it("formProblem refuses an address on the desktop for a job that stays off its graphics card", () => {
  for (const host of ["localhost:8000", "127.0.0.1:8000", "[::1]:8000", "0.0.0.0", "LOCALHOST"]) {
    const endpoint = `http://${host}/v1`;
    for (const job of JOBS) {
      const problem = formProblem({ ...formFrom(job, google()), endpoint });
      if (placesFor(job).includes("desktop")) expect([job, problem]).toEqual([job, null]);
      else expect([job, problem]).toEqual([job, expect.stringMatching(/address on the desktop/)]);
    }
  }
  expect(formProblem({ ...formFrom("decide", decide()), endpoint: "https://localhost.vt.edu/v1" })).toBeNull();
});

it("formFrom does not take over a place that the job may not use", () => {
  expect(formFrom("decide", { ...decide(), runs_on: "desktop" }).runs_on).toBe("");
  expect(formFrom("code_reader", { ...decide(), runs_on: "desktop" }).runs_on).toBe("desktop");
});

it("writes days and start values as text", () => {
  const noon = new Date(2027, 0, 14, 12).getTime() / 1000;
  expect(model.dayText("2027-01-04")).toBe("4 Jan 2027");
  expect(model.dayOf(noon)).toBe("2027-01-14");
  expect(model.endText("2027-01-14", noon)).toBe("This model ends on 14 Jan 2027.");
  expect(model.endText("2027-01-13", noon)).toBe("This model ended on 13 Jan 2027. Choose another one.");
  expect(model.startText([2, 3])).toBe("2 to 3");
  expect(model.startText(0)).toBe("0");
  expect(model.startText(undefined)).toBe("not reported");
});

describe("candidates", () => {
  it("uses the campus address that the Python programs use", () => {
    const python = fs.readFileSync(new URL("../../../common/hive_common/model_services.py", import.meta.url), "utf8");
    expect(python).toContain(`CAMPUS_URL = "${model.CAMPUS_URL}"`);
  });

  it("names only jobs of the list, and lists campus models first", () => {
    for (const job of JOBS) {
      const found = model.candidatesFor(job);
      const campus = found.map((c) => c.address === model.CAMPUS_URL);
      expect(campus).toEqual([...campus].sort((a, b) => b - a));
      for (const candidate of found) expect(candidate.job).toBe(job);
    }
    expect(JOBS.flatMap(model.candidatesFor).length).toBeGreaterThan(0);
  });

  it("leaves a new choice without candidates empty", () => {
    expect(formFrom("cloud_perception")).toMatchObject({ endpoint: "", runs_on: "" });
    expect(formFrom("done_judge")).toMatchObject({ endpoint: "", runs_on: "" });
  });
});

describe("withCandidate", () => {
  const old = { job: "done_judge", model_id: "m1", endpoint: "https://h.example/v1", runs_on: "cloud", vendor: "A",
    data_terms: "kept", ends_on: "2027-01-14", thinking: "high" };

  it("drops what was said about another model", () => {
    const form = model.withCandidate(old, { model: "m2", address: "https://b.example/v1" });
    expect(form).toMatchObject({ model_id: "m2", vendor: "", data_terms: "", ends_on: "", thinking: "" });
    expect(model.withCandidate(old, { model: "m1", address: null })).toMatchObject({ vendor: "A", data_terms: "kept" });
  });

  it("keeps a typed address for a candidate without one, but never the campus address", () => {
    expect(model.withCandidate(old, { model: "m2", address: null }).endpoint).toBe("https://h.example/v1");
    expect(model.withCandidate({ ...old, endpoint: model.CAMPUS_URL }, { model: "m2", address: null }).endpoint).toBe("");
  });
});
