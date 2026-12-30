// @vitest-environment jsdom
// Tests the review with the real store and requests: the panes, answers, margins, both verdicts, and a stale bundle.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { example } from "../testing/fixtures.js";
import { ReviewPage } from "./ReviewPage.jsx";

const bundle = example("onboarding", "review_bundle--rover");
const plan = example("onboarding", "test_plan--rover");
const pkg = example("package", "package--rover-01");
const run = { schema: "hive.onboarding_run/v1", run_id: "c7", robot_id: "rover-01", state: "reviewing", changed_at: 1805000500, plan_hash: plan.plan_hash };
const RUN = "/api/composer/runs/c7";
const clean = { ...bundle, bundle_hash: `sha256:${"b".repeat(64)}`, questions: [] };
let served;
let sent;
let answer;
let gate;

beforeEach(() => {
  sent = [];
  gate = null;
  answer = { status: 200, body: run };
  served = { [`${RUN}/bundle`]: bundle, [`${RUN}/plan`]: plan, "/api/composer/robots/rover-01/versions/1/package.json": pkg };
  setName("Maya");
  vi.stubGlobal("fetch", async (path, init) => {
    if (init.method === "POST") sent.push({ path, body: JSON.parse(init.body) });
    if (init.method !== "POST") await gate;
    const { status, body } = init.method === "POST" ? answer : { status: served[path] ? 200 : 404, body: served[path] };
    return { status, ok: status < 300, text: async () => (body ? JSON.stringify(body) : "") };
  });
  setSlices({ robots: [], runs: [run] });
  service(true);
});
afterEach(() => vi.unstubAllGlobals());

const service = (up) => act(() => setSlices({ conn: { ...getStore().conn, composer: { up, since: 100 } } }));
const button = (name) => screen.getByRole("button", { name });
const press = (name) => act(async () => fireEvent.click(button(name)));
const pane = (name) => press(new RegExp(`^${name}`));
const nav = () => within(screen.getByRole("navigation", { name: "Parts of the review" }));

async function draw() {
  const view = render(<ReviewPage run={run} />);
  await screen.findByRole("region", { name: "Decision" });
  return view;
}

describe("ReviewPage", () => {
  it("names the version, both hashes and the number of tests", async () => {
    await draw();
    expect(screen.getByRole("heading", { name: "Review rover-01, version 1" })).toBeTruthy();
    const decision = within(screen.getByRole("region", { name: "Decision" }));
    expect(decision.getByText("1e6ed65d77d6")).toBeTruthy();
    expect(decision.getByText("64879f7d6b96")).toBeTruthy();
    expect(decision.getByText(new RegExp(`these ${plan.tests.length} tests`))).toBeTruthy();
  });

  it("opens every pane and marks it as viewed", async () => {
    await draw();
    const titles = ["Warnings", "Facts", "Limits", "Skills", "Gaps", "Streams", "Remote control", "Test plan"];
    for (const title of titles) {
      await act(async () => fireEvent.click(nav().getByRole("button", { name: new RegExp(`^${title}`) })));
      expect(screen.getByRole("region", { name: title }).textContent).not.toBe("");
    }
    expect(nav().getAllByText("viewed")).toHaveLength(titles.length + 1);
    for (const { test_id } of plan.tests) expect(screen.getAllByText(new RegExp(`${test_id},`)).length).toBeGreaterThan(0);
  });

  it("does not approve while a question is open", async () => {
    await draw();
    expect(button("Approve").disabled).toBe(true);
    expect(await screen.findByText("Answer the open questions first.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send my answers" })).toBeNull();
  });

  it("sends the answers and margins together, once", async () => {
    await draw();
    await press("Confirm");
    await pane("Limits");
    await press("State a margin for base.speed");
    fireEvent.change(screen.getByLabelText("Stricter value in m/s"), { target: { value: "0.15" } });
    fireEvent.change(screen.getByLabelText("Why"), { target: { value: "Creep first." } });
    await press("Add this margin");
    await press("Send my answers");
    expect(sent).toHaveLength(1);
    expect(sent[0].path).toBe(`${RUN}/review`);
    checkPage(sent[0].body);
    expect(sent[0].body).toMatchObject({
      verdict: "change",
      bundle_hash: bundle.bundle_hash,
      plan_hash: bundle.plan_hash,
      answers: [{ item_id: "q1", answer: "confirm" }],
      margins: [{ limit_id: "base.speed", value: 0.15, unit: "m/s", says: "Creep first." }],
      by: "Maya",
    });
    expect(button("Send my answers").disabled).toBe(true);
  });

  it("loads the next bundle when the run has changed, and starts it without answers", async () => {
    const { rerender } = await draw();
    await press("Confirm");
    await press("Send my answers");
    served[`${RUN}/bundle`] = clean;
    await act(async () => rerender(<ReviewPage run={{ ...run, changed_at: run.changed_at + 5 }} />));
    expect(await screen.findByText("No open questions")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send my answers" })).toBeNull();
    expect(button("Approve").disabled).toBe(false);
  });

  it("approves a bundle without questions", async () => {
    served[`${RUN}/bundle`] = clean;
    await draw();
    await vi.waitFor(() => expect(button("Approve").disabled).toBe(false));
    await press("Approve");
    checkPage(sent[0].body);
    expect(sent[0].body).toMatchObject({ verdict: "approve", bundle_hash: clean.bundle_hash, plan_hash: plan.plan_hash });
    expect(button("Approve").disabled).toBe(true);
  });

  it("does not approve a plan that is not the one of the bundle, or a robot it cannot show", async () => {
    served[`${RUN}/bundle`] = { ...clean, plan_hash: `sha256:${"c".repeat(64)}` };
    const { unmount } = await draw();
    expect(button("Approve").disabled).toBe(true);
    expect(screen.getByText("The newest version is loading.")).toBeTruthy();
    unmount();
    served[`${RUN}/bundle`] = clean;
    delete served["/api/composer/robots/rover-01/versions/1/package.json"];
    await draw();
    expect(await screen.findByText("The description of the robot is not loaded.")).toBeTruthy();
    expect(button("Approve").disabled).toBe(true);
  });

  it("rejects only with a reason", async () => {
    await draw();
    await press("Reject this version");
    const dialog = within(screen.getByRole("dialog", { name: "Reject rover-01?" }));
    expect(dialog.getByRole("button", { name: "Reject and end the run" }).disabled).toBe(true);
    fireEvent.change(dialog.getByLabelText("Why?"), { target: { value: "This is the wrong robot." } });
    await press("Reject and end the run");
    checkPage(sent[0].body);
    expect(sent[0].body).toMatchObject({ verdict: "reject", says: "This is the wrong robot." });
  });

  it("loads the new bundle on a stale hash and keeps no answer", async () => {
    await draw();
    await press("Confirm");
    answer = { status: 409, body: example("onboarding", "composer_refusal--stale") };
    served[`${RUN}/bundle`] = { ...bundle, bundle_hash: `sha256:${"d".repeat(64)}` };
    await press("Send my answers");
    expect(await screen.findByText("dddddddddddd")).toBeTruthy();
    expect(screen.getByText("The bundle changed. Here is the new one.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Send my answers" })).toBeNull();
    expect(button("Confirm").getAttribute("aria-pressed")).toBe("false");
  });

  it("shows the old bundle after a stale hash only with its buttons off, and never calls it the new one", async () => {
    served[`${RUN}/bundle`] = clean;
    await draw();
    answer = { status: 409, body: example("onboarding", "composer_refusal--stale") };
    let open;
    gate = new Promise((resolve) => (open = resolve));
    await press("Approve");
    expect(button("Approve").disabled).toBe(true);
    expect(button("Reject this version").disabled).toBe(true);
    expect(screen.queryByText(/Here is the new one/)).toBeNull();
    delete served[`${RUN}/bundle`];
    await act(async () => open());
    expect(await screen.findByRole("button", { name: "Load again" })).toBeTruthy();
    expect(button("Approve").disabled).toBe(true);
    expect(screen.queryByText(/Here is the new one/)).toBeNull();
  });

  it("can decide again when the run comes back with the same bundle", async () => {
    served[`${RUN}/bundle`] = clean;
    const { rerender } = await draw();
    await press("Approve");
    expect(button("Approve").disabled).toBe(true);
    await act(async () => rerender(<ReviewPage run={{ ...run, changed_at: run.changed_at + 5 }} />));
    await vi.waitFor(() => expect(button("Approve").disabled).toBe(false));
  });

  it("shows the description of the new bundle also when the plan stayed the same", async () => {
    const { rerender } = await draw();
    await pane("Limits");
    expect(screen.getAllByText("at most 0.3 m/s").length).toBeGreaterThan(0);
    const limits = pkg.limits.map((entry) => (entry.id === "base.speed" ? { ...entry, max: 0.15 } : entry));
    served["/api/composer/robots/rover-01/versions/1/package.json"] = { ...pkg, limits };
    served[`${RUN}/bundle`] = clean;
    const next = { ...run, changed_at: run.changed_at + 5 };
    await act(async () => setSlices({ runs: [next] }));
    await act(async () => rerender(<ReviewPage run={next} />));
    expect(await screen.findByText("bbbbbbbbbbbb")).toBeTruthy();
    expect(within(document.getElementById("about-base.speed")).getByText("at most 0.15 m/s")).toBeTruthy();
  });

  it("names the robot that measures in a test", async () => {
    served[`${RUN}/plan`] = { ...plan, tests: [{ ...plan.tests[0], observer: "drone-01" }] };
    await draw();
    await pane("Test plan");
    expect(screen.getByText(/measured by drone-01/)).toBeTruthy();
  });

  it("shows any other refusal beside the button and keeps the answers", async () => {
    await draw();
    await press("Confirm");
    answer = { status: 409, body: { schema: "hive.composer_refusal/v1", code: "wrong_state", says: "The run is past the review." } };
    await press("Send my answers");
    expect(screen.getByRole("alert").textContent).toContain("The run is past the review.");
    expect(button("Confirm").getAttribute("aria-pressed")).toBe("true");
    expect(button("Send my answers").disabled).toBe(false);
  });

  it("goes to the thing a question is about", async () => {
    served[`${RUN}/bundle`] = { ...bundle, questions: [{ ...bundle.questions[0], about: "base.speed" }] };
    await draw();
    await screen.findByRole("button", { name: "Show what it is about" });
    await press("Show what it is about");
    expect(document.activeElement.id).toBe("about-base.speed");
    expect(screen.getByRole("region", { name: "Limits" })).toBeTruthy();
  });

  it("keeps the review on screen while the Composer is down, with every button off", async () => {
    await draw();
    await press("Confirm");
    await act(async () => service(false));
    expect(button("Send my answers").disabled).toBe(true);
    expect(button("Reject this version").disabled).toBe(true);
    expect(screen.getByRole("heading", { name: bundle.questions[0].asks })).toBeTruthy();
  });

  it("offers to load again when the bundle cannot be read", async () => {
    delete served[`${RUN}/bundle`];
    render(<ReviewPage run={run} />);
    const again = await screen.findByRole("button", { name: "Load again" });
    served[`${RUN}/bundle`] = bundle;
    await act(async () => fireEvent.click(again));
    expect(await screen.findByRole("region", { name: "Decision" })).toBeTruthy();
  });
});
