// @vitest-environment jsdom
// Tests the comparison: limits, measured values, skills, the newest version, a partner robot, and a Composer that is down.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { means } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import { ComparePage } from "./ComparePage.jsx";

const plan = example("onboarding", "test_plan--rover");
const calibration = example("onboarding", "calibration--rover");
const reviewed = example("package", "package--rover-01");
const failed = example("onboarding", "test_result--pick-failed");
const { now: _now, waits_for: _wait, ...base } = example("onboarding", "onboarding_run--waits-for-person");
const run = {
  ...base,
  state: "approving",
  tests: [
    { test_id: "streams", result: "passed" },
    { test_id: "base_motion", result: "passed" },
    { test_id: "pick_box", result: "failed", says: failed.says },
    { test_id: "place_on_mule", result: "deferred", says: "Waits for mule-01." },
  ],
};
const hash = (digit) => `sha256:${String(digit).repeat(64)}`;
const record = (robot_id, version) => ({ ...example("onboarding", "robot_record--rover-live"), robot_id, version });
const V = "/api/composer/robots/rover-01/versions";
const M = "/api/composer/robots/mule-01/versions";

let files;
let posted;
let refuse;

beforeEach(() => {
  setName("Sam");
  posted = [];
  refuse = null;
  files = {
    "/api/composer/runs/c7/plan": plan,
    [`${V}/1/package.json`]: reviewed,
    [`${V}/2/package.json`]: { ...reviewed, version: 2, package_hash: hash(2) },
    [`${V}/2/calibration.json`]: calibration,
  };
  vi.stubGlobal("fetch", async (url, { method, body: text }) => {
    if (method === "POST") posted.push(checkPage(JSON.parse(text)));
    const found = method === "POST" ? { ...run, state: "starting" } : files[url];
    const [status, body] =
      method === "POST" && refuse
        ? [409, refuse]
        : found
          ? [200, found]
          : [404, { schema: "hive.composer_refusal/v1", code: "unknown_id", says: "There is no such thing here." }];
    return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  });
  setSlices({ results: { c7: [failed] }, robots: [record("rover-01", 1), record("mule-01", 2)] });
});
afterEach(() => vi.unstubAllGlobals());

const click = (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));
const approve = () => screen.findByRole("button", { name: /^Approve/ });

it("puts the changed limits beside the reviewed ones, with the rule", async () => {
  render(<ComparePage run={run} />);
  await approve();
  const cells = within(screen.getByRole("table")).getAllByRole("cell").map((cell) => cell.textContent);
  expect(cells).toEqual(["Base speed", "0.3 m/s", "0.2 m/s", means("onboarding:limit_rule", "highest_tested")]);
  await click(/Limits that stay the same/);
  expect(screen.getByText("Base turn rate: at most 43.0°/s")).toBeTruthy();
  expect(screen.queryByText(/^Base speed: /)).toBeNull();
});

it("shows measured values, skills that are gone and skills that wait", async () => {
  files[`${V}/2/calibration.json`] = { ...calibration, taken_away: [{ skill: "pick", test_id: "pick_box" }] };
  render(<ComparePage run={run} />);
  await approve();
  expect(screen.getByRole("list", { name: "Measured values" }).textContent).toContain("Base stop distance0.06 mIt had no value before.");
  expect(screen.getByText("Pick: the test Pick box failed.")).toBeTruthy();
  expect(screen.getByText(/Place: needs the test Place on mule, which waits for mule-01/)).toBeTruthy();
  await click("Test results");
  expect(screen.getByText("The robot loses: Pick.")).toBeTruthy();
});

it("shows what changed on the robot only when the Composer reports it", async () => {
  const { unmount } = render(<ComparePage run={run} />);
  await approve();
  expect(screen.queryByText(/was approved$/)).toBeNull();
  unmount();
  const drift = example("onboarding", "drift_report--new-code");
  files["/api/composer/robots/rover-01/drift"] = drift;
  render(<ComparePage run={run} />);
  expect(await screen.findByText(drift.changes[0].what)).toBeTruthy();
});

it("approves the newest version of the run, not the first one", async () => {
  files[`${V}/3/calibration.json`] = { ...calibration, version: 3 };
  files[`${V}/3/package.json`] = { ...reviewed, version: 3, package_hash: hash(3) };
  render(<ComparePage run={run} />);
  await approve();
  await click("Approve version 3");
  expect(posted[0].versions).toEqual([{ robot_id: "rover-01", version: 3, package_hash: hash(3) }]);
});

it("never shows the versions of one run under another", async () => {
  const { rerender } = render(<ComparePage run={run} />);
  await approve();
  rerender(<ComparePage run={{ ...run, run_id: "c8" }} />);
  await act(async () => {});
  expect(screen.queryByRole("button", { name: /^Approve/ })).toBeNull();
});

it("covers the partner whose waiting test ran in this run", async () => {
  const [streams, , , place] = plan.tests;
  const { deferred: _gone, ...ran } = place;
  files["/api/composer/runs/c7/plan"] = { ...plan, tests: [streams, { ...ran, robot_id: "mule-01" }] };
  const mule = example("package", "package--mule-01");
  files[`${M}/2/package.json`] = { ...mule, version: 2 };
  // Version 3 comes from a run that was closed before its tests, so it has no calibration.
  files[`${M}/3/package.json`] = { ...mule, version: 3 };
  files[`${M}/4/package.json`] = { ...mule, version: 4, package_hash: hash(4) };
  files[`${M}/4/calibration.json`] = { ...calibration, robot_id: "mule-01", version: 4, reviewed_version: 2, limits: [], measurements: [], pending: [] };
  const tests = [{ test_id: "streams", result: "passed" }, { test_id: "place_on_mule", result: "passed" }];
  render(<ComparePage run={{ ...run, tests }} />);
  await approve();
  expect(within(screen.getByRole("region", { name: "mule-01" })).getByText("No limit changed.")).toBeTruthy();
  await click("Approve these versions");
  expect(posted[0].versions.map((v) => [v.robot_id, v.version])).toEqual([["rover-01", 2], ["mule-01", 4]]);
});

it("loads the new version after a refusal for an old one", async () => {
  render(<ComparePage run={run} />);
  await approve();
  refuse = example("onboarding", "composer_refusal--stale");
  files[`${V}/2/package.json`] = { ...reviewed, version: 2, package_hash: hash(5) };
  await click("Approve version 2");
  expect(await screen.findByTitle(hash(5))).toBeTruthy();
  refuse = null;
  await click("Approve version 2");
  expect(posted.at(-1).versions[0].package_hash).toBe(hash(5));
});

it("offers no approval when the calibrated version is missing, and loads again on request", async () => {
  delete files[`${V}/2/calibration.json`];
  render(<ComparePage run={run} />);
  expect((await screen.findByRole("alert")).textContent).toContain("no calibrated version of rover-01");
  expect(screen.queryByRole("button", { name: /^Approve/ })).toBeNull();
  files[`${V}/2/calibration.json`] = calibration;
  await click("Load again");
  expect(await approve()).toBeTruthy();
});

it("keeps the comparison on screen and turns the buttons off when the Composer stops answering", async () => {
  render(<ComparePage run={run} />);
  await approve();
  await act(async () => setSlices({ conn: { ...getStore().conn, composer: { up: false, since: 100 } } }));
  expect(screen.getByText("The Composer does not answer.")).toBeTruthy();
  expect(screen.getByRole("table")).toBeTruthy();
  expect((await approve()).disabled).toBe(true);
});
