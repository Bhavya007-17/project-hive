// @vitest-environment jsdom
// Tests the last decision: what each verdict sends, what it needs first, and a version that changed meanwhile.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { example } from "../testing/fixtures.js";
import { FinalApproval } from "./FinalApproval.jsx";

const { now: _now, waits_for: _wait, ...base } = example("onboarding", "onboarding_run--waits-for-person");
const tests = [
  { test_id: "streams", result: "passed" },
  { test_id: "pick_box", result: "failed", says: "The gripper closed beside the box." },
  { test_id: "place_on_mule", result: "deferred", says: "Waits for mule-01." },
];
const run = { ...base, state: "approving", tests };
const { versions } = example("onboarding", "final_decision--test-again");
const both = example("onboarding", "final_decision--mule-and-its-partner").versions;

let sent;
let answer;
const button = (name) => screen.getByRole("button", { name });
const click = (name) => act(async () => fireEvent.click(button(name)));
const reason = (value) => fireEvent.change(screen.getByLabelText("Reason"), { target: { value } });

beforeEach(() => {
  sent = [];
  answer = { status: 200, body: { ...run, state: "starting" } };
  setName("Sam");
  vi.stubGlobal("fetch", async (url, { method, body }) => {
    sent.push([method, String(url), checkPage(JSON.parse(body))]);
    return new Response(JSON.stringify(answer.body), { status: answer.status, headers: { "content-type": "application/json" } });
  });
});
afterEach(() => vi.unstubAllGlobals());

it("approves exactly the version on screen, with its hash", async () => {
  render(<FinalApproval run={run} versions={versions} />);
  expect(screen.getByText(versions[0].package_hash.slice(0, 19))).toBeTruthy();
  await click("Approve version 2");
  expect(sent).toEqual([
    ["POST", "/api/composer/runs/c7/approval", { schema: "hive.final_decision/v1", versions, verdict: "approve", by: "Sam" }],
  ]);
});

it("covers a partner robot with the same click", async () => {
  render(<FinalApproval run={run} versions={both} />);
  expect(screen.getByText(/mule-01, version 2/)).toBeTruthy();
  expect(screen.getByText(/rover-01, version 3/)).toBeTruthy();
  await click("Approve these versions");
  expect(sent[0][2].versions).toEqual(both);
});

it("runs chosen tests again only with tests and a reason, and leaves out deferred ones", async () => {
  render(<FinalApproval run={run} versions={versions} />);
  await click("Test again");
  expect(screen.getAllByRole("checkbox")).toHaveLength(2);
  expect(button("Run these tests again").disabled).toBe(true);
  fireEvent.click(screen.getByRole("checkbox", { name: /Pick box/ }));
  expect(screen.getByText("Give a reason.")).toBeTruthy();
  reason("The box stood crooked.");
  await click("Run these tests again");
  expect(sent[0][2]).toMatchObject({ verdict: "test_again", tests: ["pick_box"], says: "The box stood crooked." });
});

it("rejects only with a reason, and says what that means", async () => {
  render(<FinalApproval run={run} versions={versions} />);
  await click("Reject");
  expect(screen.getByText("This closes the run. The robot must be added again.")).toBeTruthy();
  expect(button("Reject and close the run").disabled).toBe(true);
  reason("Wrong arm mounted.");
  await click("Reject and close the run");
  expect(sent[0][2]).toMatchObject({ verdict: "reject", says: "Wrong arm mounted." });
  expect(sent[0][2]).not.toHaveProperty("tests");
});

it("goes back from a choice without sending anything", async () => {
  render(<FinalApproval run={run} versions={versions} />);
  await click("Reject");
  await click("Back");
  expect(button("Approve version 2")).toBeTruthy();
  expect(sent).toEqual([]);
});

it("asks for the newest version when the one on screen is not it any more", async () => {
  answer = { status: 409, body: example("onboarding", "composer_refusal--stale") };
  const onStale = vi.fn();
  render(<FinalApproval onStale={onStale} run={run} versions={versions} />);
  await click("Approve version 2");
  expect(onStale).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("alert").textContent).toContain(answer.body.says);
  expect(screen.getByText(/The app loads the newest version/)).toBeTruthy();
});

it("is off while the Composer does not answer and when the run waits for nothing", () => {
  const { rerender } = render(<FinalApproval disabled run={run} versions={versions} />);
  expect(screen.getAllByRole("button").every((b) => b.disabled)).toBe(true);
  rerender(<FinalApproval run={{ ...run, state: "starting" }} versions={versions} />);
  expect(screen.getAllByRole("button").every((b) => b.disabled)).toBe(true);
});
