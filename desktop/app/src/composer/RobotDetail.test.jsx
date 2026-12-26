// @vitest-environment jsdom
// Tests the page of one robot: its version, gaps, description and approvals, and a robot without a version.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clearPackages } from "../api/packages.js";
import { getStore, setSlices } from "../api/store.js";
import { example } from "../testing/fixtures.js";
import { RobotDetail } from "./RobotDetail.jsx";

const record = example("onboarding", "robot_record--rover-live");
const final = example("onboarding", "robot_approval--final");
const pkg = example("package", "package--rover-01");
const { package_hash: _hash, ...earlier } = { ...final, kind: "review", version: 1, at: final.at - 1000, by: "Alex" };
const ROBOT = "/api/composer/robots/rover-01";
let replies;
let asked;

beforeEach(() => {
  clearPackages();
  asked = [];
  replies = {
    [`${ROBOT}/gaps`]: example("onboarding", "gap_report--rover"),
    [`${ROBOT}/drift`]: example("onboarding", "drift_report--new-code"),
    [`${ROBOT}/versions/2/package.json`]: pkg,
    "/api/composer/approvals": [earlier, final, { ...final, robot_id: "mule-01", by: "Sam" }],
  };
  vi.stubGlobal("fetch", async (path) => {
    asked.push(path);
    const body = replies[path];
    return body ? { status: 200, ok: true, text: async () => JSON.stringify(body) } : { status: 404, ok: false, text: async () => "" };
  });
});
afterEach(() => vi.unstubAllGlobals());

function draw(robots, id = "rover-01", up = true) {
  setSlices({ robots, runs: [], conn: { ...getStore().conn, composer: { up, since: 100 } } });
  return act(async () => render(<RobotDetail now={record.changed_at + 60} robotId={id} />));
}

describe("RobotDetail", () => {
  it("shows version, change, gaps and its description", async () => {
    await draw([record]);
    expect(screen.getByText(/^Version 2, package 2ff980fecb96/)).toBeTruthy();
    expect(await screen.findByText("It changed since the approval")).toBeTruthy();
    expect(screen.getByText("The command timeout of the base is off.")).toBeTruthy();
    fireEvent.click(await screen.findByRole("button", { name: /^Limits/ }));
    expect(screen.getAllByText("at most 0.3 m/s").length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: /State a margin/ })).toBeNull();
  });

  it("says that gaps and approvals are not loaded, and names the version of the gaps", async () => {
    const saved = replies;
    replies = {};
    vi.stubGlobal("fetch", async () => new Promise(() => {}));
    const { unmount } = await draw([record]);
    expect(screen.getByText("Loading the gaps.")).toBeTruthy();
    expect(screen.getByText("Loading the approvals.")).toBeTruthy();
    unmount();
    vi.stubGlobal("fetch", async () => ({ status: 502, ok: false, text: async () => "" }));
    const { unmount: close } = await draw([record], "rover-01", false);
    expect(await screen.findByText("The gaps are not loaded.")).toBeTruthy();
    expect(screen.getByText("The approvals are not loaded.")).toBeTruthy();
    close();
    vi.stubGlobal("fetch", async (path) => ({ status: 200, ok: true, text: async () => JSON.stringify(saved[path]) }));
    await draw([record]);
    expect(await screen.findByText("These are the gaps of version 1.")).toBeTruthy();
  });

  it("lists only its own approvals, the newest first", async () => {
    await draw([record]);
    const lines = (await screen.findAllByText(/approved version/)).map((line) => line.textContent);
    expect(lines).toHaveLength(2);
    expect(lines[0]).toMatch(/^Maya approved version 2 on 2027-/);
    expect(lines[1]).toMatch(/^Alex approved version 1 on 2027-/);
    expect(screen.queryByText(/Sam approved/)).toBeNull();
  });

  it("says when no version is approved, and asks for no description", async () => {
    const { version: _version, package_hash: _package, ...fresh } = record;
    replies["/api/composer/approvals"] = [];
    await draw([{ ...fresh, state: "new", run_id: "c7", paused: [] }]);
    expect(screen.getByText("This robot has no approved version.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open its run c7" }).getAttribute("href")).toBe("#/composer/run/c7");
    expect(screen.getByText("No approval yet")).toBeTruthy();
    expect(asked.some((path) => /versions|gaps/.test(path))).toBe(false);
  });

  it("says when there is no such robot, but not before the list is there", async () => {
    await draw([record], "rover-09");
    expect(screen.getByText("There is no robot rover-09")).toBeTruthy();
    await draw(null, "rover-08");
    expect(screen.getByText("Loading rover-08.")).toBeTruthy();
    expect(screen.queryByText("There is no robot rover-08")).toBeNull();
  });
});
