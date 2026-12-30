// @vitest-environment jsdom
// Tests the re-arm of one robot: the tick, the page that is sent, a newer stop, refusals, old values, and the words after it.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { useRobotStatus } from "../api/hooks.js";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { noteServerTime } from "../api/time.js";
import { means } from "../api/words.js";
import { example, fleetStatus, missionStateAt } from "../testing/fixtures.js";
import { ToastRegion } from "../ui/Toasts.jsx";
import { clearRefusals } from "./fleetModel.js";
import { RearmDialog } from "./RearmDialog.jsx";
import { RefusedList } from "./RefusedList.jsx";

let sent;
let answer;
let onClose;

const setFleet = (change, blocked = []) => {
  const fleet = fleetStatus({ "rover-01": change ?? {} });
  fleet.robots[0].rearm_blocked = blocked;
  noteServerTime(fleet.sent_at);
  act(() => setSlices({ fleet, conn: { ...getStore().conn, fleet: { up: true, since: 1 } } }));
};
const refuse = (code, text) => {
  const body = { ...example("gateway", "gateway_answer--refused"), refused: [{ code, text }] };
  answer = { status: 409, body: checkPage(body) };
};

function Live() {
  return (
    <>
      <RearmDialog onClose={onClose} status={useRobotStatus("rover-01")} />
      <RefusedList robotId="rover-01" />
      <ToastRegion />
    </>
  );
}
const button = () => screen.getByRole("button", { name: "Re-arm rover-01" });
const box = () => screen.getByRole("checkbox", { name: "I looked at the robot" });
const press = () => act(async () => fireEvent.click(button()));

beforeEach(() => {
  sent = [];
  onClose = vi.fn();
  answer = { status: 200, body: example("gateway", "gateway_answer--armed") };
  vi.stubGlobal("fetch", async (path, init) => {
    sent.push({ path, method: init.method, body: JSON.parse(init.body) });
    if (answer === null) throw new TypeError("Failed to fetch");
    return { ok: answer.status < 300, status: answer.status, text: async () => JSON.stringify(answer.body) };
  });
  setName("Sam");
  setFleet();
});
afterEach(() => {
  clearRefusals();
  vi.unstubAllGlobals();
});

describe("re-arm", () => {
  it("waits for the look at the robot, then sends the name and the stop the person saw", async () => {
    render(<Live />);
    expect(screen.getByText("Look at rover-01. Is the space around it free?")).toBeTruthy();
    expect(button().disabled).toBe(true);
    await press();
    expect(sent).toEqual([]);
    fireEvent.click(box());
    await press();
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatchObject({ method: "POST", path: "/api/gw/rover-01/rearm" });
    expect(checkPage(sent[0].body)).toMatchObject({ by: "Sam", latch_epoch: 12, looked_at_robot: true });
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(screen.getByText("rover-01 is re-armed. It has not moved.")).toBeTruthy();
  });

  it("names Resume as the next step when the mission is suspended", async () => {
    act(() => setSlices({ mission: { ...missionStateAt(77), state: "suspended" } }));
    render(<Live />);
    fireEvent.click(box());
    await press();
    expect(screen.getByText("rover-01 is re-armed. It has not moved. Press Resume in the Mission tab.")).toBeTruthy();
  });

  it("a newer stop takes the tick away, so nobody re-arms a stop they have not seen", async () => {
    render(<Live />);
    fireEvent.click(box());
    setFleet({ latch_epoch: 13 });
    expect(box().checked).toBe(false);
    expect(button().disabled).toBe(true);
    expect(screen.getByText("A newer stop came in. Look again.")).toBeTruthy();
    fireEvent.click(box());
    expect(screen.queryByText("A newer stop came in. Look again.")).toBeNull();
    await press();
    expect(sent[0].body.latch_epoch).toBe(13);
  });
});

describe("what stops it", () => {
  it("a check that would refuse grays the button with its words", () => {
    setFleet({}, ["clock_not_synced"]);
    render(<Live />);
    fireEvent.click(box());
    expect(button().disabled).toBe(true);
    expect(screen.getByText(means("gateway:refusal", "clock_not_synced"))).toBeTruthy();
  });

  it("a physical stop that is not reported needs the person, not the button", () => {
    setFleet({ e_stop: "unknown" }, ["physical_stop_unknown"]);
    render(<Live />);
    expect(screen.getByText("The robot does not report its physical stop. Check it on the robot.")).toBeTruthy();
    fireEvent.click(box());
    expect(button().disabled).toBe(false);
  });

  it("old values: the fleet service is down", () => {
    render(<Live />);
    fireEvent.click(box());
    act(() => setSlices({ conn: { ...getStore().conn, fleet: { up: false, since: 1 } } }));
    expect(button().disabled).toBe(true);
    expect(screen.getByText(/The values are old/)).toBeTruthy();
  });

  it("a refusal is shown in the box and noted for the robot", async () => {
    refuse("robot_fault", "The motor board reports a stall.");
    render(<Live />);
    fireEvent.click(box());
    await press();
    expect(screen.getByRole("alert").textContent).toContain("The motor board reports a stall.");
    expect(screen.getAllByText("The motor board reports a stall.")).toHaveLength(2);
    expect(onClose).not.toHaveBeenCalled();
  });

  it("latch_changed asks for a new look", async () => {
    refuse("latch_changed", "A newer stop came after the one you saw.");
    render(<Live />);
    fireEvent.click(box());
    await press();
    expect(screen.getByText("A newer stop came in. Look again.")).toBeTruthy();
    expect(box().checked).toBe(false);
    expect(button().disabled).toBe(true);
  });

  it("a gateway that does not answer is an error, but no refusal", async () => {
    answer = null;
    render(<Live />);
    fireEvent.click(box());
    await press();
    expect(screen.getByRole("alert").textContent).toContain("The gateway of rover-01 does not answer.");
    expect(screen.getByText("The gateway has refused nothing from this window.")).toBeTruthy();
    expect(screen.queryByText(/is re-armed/)).toBeNull();
  });
});
