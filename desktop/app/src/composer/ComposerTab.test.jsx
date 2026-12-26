// @vitest-environment jsdom
// Tests which screen the Composer tab shows for each address and each state of a run, and how it closes a run.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { startClient } from "../api/client.js";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { example } from "../testing/fixtures.js";
import ComposerTab from "./ComposerTab.jsx";

vi.mock("../calibrate/CalibrationPage.jsx", () => ({ CalibrationPage: ({ run }) => <p>calibration of {run.run_id}</p> }));
vi.mock("../calibrate/ComparePage.jsx", () => ({ ComparePage: ({ run }) => <p>comparison of {run.run_id}</p> }));

const rover = example("onboarding", "robot_record--rover-live");
const base = example("onboarding", "onboarding_run--pick-a-setup");
const held = example("onboarding", "onboarding_run--button-held");
const final = example("onboarding", "robot_approval--final");
const { setups: _setups, ...bare } = base;
const inState = (state, more = {}) => ({ ...bare, state, ...more });
let sent;
let reply;
let port;
let client;

const service = (up) => act(() => setSlices({ conn: { ...getStore().conn, composer: { up, since: 100 } } }));
const press = (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

beforeEach(() => {
  sent = [];
  reply = { status: 200, body: base };
  setName("Maya");
  vi.stubGlobal("fetch", async (path, init) => {
    if (init.method === "POST") {
      sent.push({ path, body: JSON.parse(init.body) });
      return { status: reply.status, ok: reply.status < 300, text: async () => JSON.stringify(reply.body) };
    }
    const body = path === "/api/composer/approvals" ? [final] : null;
    return body ? { status: 200, ok: true, text: async () => JSON.stringify(body) } : { status: 404, ok: false, text: async () => "" };
  });
  port = { sent: [], postMessage: (message) => port.sent.push(message) };
  client = startClient(port);
});
afterEach(() => {
  client.close();
  vi.unstubAllGlobals();
});

function draw(parts, { robots = [rover], runs = [], up = true } = {}) {
  setSlices({ robots, runs });
  service(up);
  return act(async () => render(<ComposerTab parts={parts} />));
}
const openRun = (run, ...more) => draw(["run", run.run_id, ...more], { runs: [run] });

describe("the address", () => {
  it("opens the list, the form, the filled form and one robot", async () => {
    await draw([]);
    expect(screen.getByRole("heading", { name: "Robots" })).toBeTruthy();
    await draw(["add"]);
    expect(screen.getByRole("heading", { name: "Add a robot" })).toBeTruthy();
    await draw(["add", "rover-01"]);
    expect(screen.getByRole("heading", { name: "Add rover-01 again" })).toBeTruthy();
    await draw(["robot", "rover-01"]);
    expect(screen.getByRole("heading", { name: "rover-01", level: 2 })).toBeTruthy();
  });

  it("says when a run does not exist, but not before the list is there", async () => {
    await draw(["run", "c99"], { runs: null });
    expect(screen.getByText("Loading run c99.")).toBeTruthy();
    await act(async () => setSlices({ runs: [base] }));
    expect(screen.getByText("There is no run c99")).toBeTruthy();
  });

  it("shows a run that just started before the list has it", async () => {
    const view = await draw(["add", "rover-01"], { runs: [] });
    reply = { status: 200, body: inState("reading", { says: "Reading 12 files." }) };
    for (const mark of screen.getAllByRole("checkbox", { name: / not provided$/ })) fireEvent.click(mark);
    fireEvent.change(screen.getByLabelText("Repository"), { target: { value: "https://git.example/rover" } });
    fireEvent.change(screen.getByLabelText("Commit"), { target: { value: "4f1c".repeat(10) } });
    fireEvent.change(screen.getByLabelText("Path in the repository"), { target: { value: "src" } });
    await press("Start reading");
    await vi.waitFor(() => expect(window.location.hash).toBe(`#/composer/run/${base.run_id}`));
    await act(async () => view.rerender(<ComposerTab parts={["run", base.run_id]} />));
    expect(screen.queryByText(`There is no run ${base.run_id}`)).toBeNull();
    expect(screen.getByText("Reading 12 files.")).toBeTruthy();
    await act(async () => setSlices({ runs: [base] }));
    expect(screen.getByRole("heading", { name: "Which set-up runs on the robot?" })).toBeTruthy();
  });

  it("asks for the Composer's lists only while it is open", async () => {
    const { unmount } = await draw([]);
    expect(port.sent).toContainEqual({ type: "composer", on: true });
    unmount();
    expect(port.sent.at(-1)).toEqual({ type: "composer", on: false });
  });
});

describe("the state of a run", () => {
  it.each(["intake", "reading"])("%s shows what happens now", async (state) => {
    await openRun(inState(state, { says: "Reading 12 files." }));
    expect(screen.getByText("Reading 12 files.")).toBeTruthy();
  });

  it("picking_setup asks for the set-up", async () => {
    await openRun(base);
    expect(screen.getByRole("heading", { name: "Which set-up runs on the robot?" })).toBeTruthy();
  });

  it("reviewing opens the review", async () => {
    await openRun(inState("reviewing"));
    expect(screen.getByRole("heading", { name: "Review rover-01" })).toBeTruthy();
  });

  it.each(["ready", "calibrating", "suspended", "starting"])("%s opens the calibration", async (state) => {
    await openRun({ ...held, state });
    expect(screen.getByText(`calibration of ${held.run_id}`)).toBeTruthy();
  });

  it("approving compares the versions, and its tests stay in reach", async () => {
    const run = { ...held, state: "approving" };
    const { unmount } = await openRun(run);
    expect(screen.getByText(`comparison of ${run.run_id}`)).toBeTruthy();
    expect(screen.getByRole("link", { name: "See the tests" }).getAttribute("href")).toBe(`#/composer/run/${run.run_id}/tests`);
    unmount();
    await openRun(run, "tests");
    expect(screen.getByText(`calibration of ${run.run_id}`)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Back to the run" })).toBeTruthy();
  });

  it("done names the version that went live", async () => {
    await openRun(inState("done"));
    expect(await screen.findByRole("heading", { name: "Live as version 2" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Close this run" })).toBeNull();
  });

  it("done names the version once the Composer is back", async () => {
    const answer = globalThis.fetch;
    vi.stubGlobal("fetch", async () => ({ status: 502, ok: false, text: async () => "" }));
    const run = inState("done");
    await draw(["run", run.run_id], { runs: [run], up: false });
    expect(screen.queryByText(/version 2/)).toBeNull();
    vi.stubGlobal("fetch", answer);
    await act(async () => service(true));
    expect(await screen.findByRole("heading", { name: "Live as version 2" })).toBeTruthy();
  });

  it("done says when a later version is in use", async () => {
    const run = inState("done");
    await draw(["run", run.run_id], { runs: [run], robots: [{ ...rover, version: 3 }] });
    expect(await screen.findByRole("heading", { name: "Went live as version 2" })).toBeTruthy();
    expect(screen.getByText("Version 3 is in use now.")).toBeTruthy();
  });

  it("failed says why and reads again", async () => {
    await openRun(inState("failed", { says: "The body file has two roots." }));
    expect(screen.getByText("The body file has two roots.")).toBeTruthy();
    await press("Read again");
    expect(sent[0].path).toBe(`/api/composer/runs/${base.run_id}/commands`);
    checkPage(sent[0].body);
    expect(sent[0].body.command).toBe("read_again");
    await press("Add again");
    expect(window.location.hash).toBe("#/composer/add/rover-01");
  });
});

describe("closing a run", () => {
  it("asks first, then sends the command", async () => {
    await openRun(base);
    await press("Close this run");
    expect(sent).toEqual([]);
    await press("Keep it open");
    expect(screen.queryByRole("dialog")).toBeNull();
    await press("Close this run");
    await press(`Close run ${base.run_id}`);
    checkPage(sent[0].body);
    expect(sent[0].body.command).toBe("close");
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("shows a refusal in the dialog", async () => {
    reply = { status: 409, body: { schema: "hive.composer_refusal/v1", code: "wrong_state", says: "A test is running." } };
    await openRun(base);
    await press("Close this run");
    await press(`Close run ${base.run_id}`);
    expect(within(screen.getByRole("dialog")).getByRole("alert").textContent).toContain("A test is running.");
  });
});

describe("a silent Composer", () => {
  it("keeps the last list on screen and says what still works", async () => {
    await draw([], { up: false });
    expect(screen.getByText("The Composer does not answer.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "rover-01" })).toBeTruthy();
  });

  it("says it once on a run, and turns its buttons off", async () => {
    await draw(["run", base.run_id], { runs: [base], up: false });
    expect(screen.getAllByText("The Composer does not answer.")).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Close this run" }).disabled).toBe(true);
    for (const { title } of base.setups) expect(screen.getByRole("button", { name: title }).disabled).toBe(true);
  });
});
