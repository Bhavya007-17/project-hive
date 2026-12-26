// @vitest-environment jsdom
// Tests the robot list: open runs on top, the state of each robot, a change since the approval, and the empty screen.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { label } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import { RobotList } from "./RobotList.jsx";

const rover = example("onboarding", "robot_record--rover-live");
const drift = example("onboarding", "drift_report--new-code");
const waiting = example("onboarding", "onboarding_run--waits-for-person");
const now = rover.changed_at + 120;
let reports;

beforeEach(() => {
  reports = {};
  vi.stubGlobal("fetch", async (path) => {
    const found = reports[path.split("/")[4]];
    return found ? { status: 200, ok: true, text: async () => JSON.stringify(found) } : { status: 404, ok: false, text: async () => "" };
  });
});
afterEach(() => vi.unstubAllGlobals());

const mule = { ...rover, robot_id: "mule-01", state: "new", paused: [], no_commands: "The owner has not named the command entry." };
delete mule.version;
delete mule.package_hash;

describe("RobotList", () => {
  it("shows state, version, paused skills and a robot that Hive only reads", async () => {
    render(<RobotList now={now} robots={[rover, mule]} runs={[]} />);
    const card = within(screen.getByRole("link", { name: "rover-01" }).closest("li"));
    expect(card.getByText(label("onboarding:robot_state", "live"))).toBeTruthy();
    expect(card.getByText(/^Version 2, changed /)).toBeTruthy();
    expect(card.getByText("Pick is paused. The arm settings changed since the approval.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "rover-01" }).getAttribute("href")).toBe("#/composer/robot/rover-01");
    const other = within(screen.getByRole("link", { name: "mule-01" }).closest("li"));
    expect(other.getByText(/^No approved version, changed /)).toBeTruthy();
    expect(other.getByText(/The owner has not named the command entry\./)).toBeTruthy();
  });

  it("shows a change since the approval on the card of that robot only", async () => {
    reports["rover-01"] = drift;
    render(<RobotList now={now} robots={[rover, mule]} runs={[]} />);
    expect(await screen.findAllByText("It changed since the approval")).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Add rover-01 again" }));
    expect(window.location.hash).toBe("#/composer/add/rover-01");
  });

  it("puts an open run on top with what it waits for, and keeps an ended one in reach", () => {
    render(<RobotList now={now} robots={[rover]} runs={[waiting, { ...waiting, run_id: "c5", state: "failed" }]} />);
    const open = screen.getByRole("link", { name: `Open run ${waiting.run_id}` });
    expect(open.compareDocumentPosition(screen.getByRole("link", { name: "rover-01" })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(open.getAttribute("href")).toBe(`#/composer/run/${waiting.run_id}`);
    expect(screen.queryByRole("link", { name: "Run c5" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: /Earlier runs/ }));
    expect(screen.getByRole("link", { name: "Run c5" }).getAttribute("href")).toBe("#/composer/run/c5");
  });

  it("says what to do first when there is no robot", () => {
    render(<RobotList now={now} robots={[]} runs={[]} />);
    expect(screen.getByText("No robot yet")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Add a robot" }));
    expect(window.location.hash).toBe("#/composer/add");
  });
});
