// @vitest-environment jsdom
// Tests one robot card: values with their source, tones, what is missing, paused skills, the question badge, stop and re-arm.
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { margin, means } from "../api/words.js";
import { closeStopRun } from "../stop/useStop.js";
import { example, fleetStatus } from "../testing/fixtures.js";
import { RobotCard } from "./RobotCard.jsx";

const NOW = 1798113600;
const INDEX = { "rover-01": 0, "mule-01": 1, "drone-01": 2 };

function robot(id, change = {}, extra = {}) {
  const fleet = fleetStatus({ [id]: change });
  const status = fleet.robots[INDEX[id]];
  for (const [name, value] of Object.entries(extra)) status[name] = { value, from: "agent", seen_at: NOW };
  checkPage(fleet);
  return status;
}
const draw = (status, props) => render(<RobotCard name="Sam" now={NOW} stale={false} status={status} {...props} />);
/* The tile with this name: its heading, its value and its source. */
const tile = (name) => screen.getByText(name).parentElement;

describe("the values", () => {
  it("each show their source and age", () => {
    draw(robot("rover-01"));
    expect(tile("Battery").textContent).toContain("23.9 V");
    expect(tile("Battery").textContent).toMatch(/gateway.*just now/);
    expect(tile("Onboarding").textContent).toContain("composer");
    expect(tile("Onboarding").textContent).not.toMatch(/old/i);
  });

  it("the battery has no color, even when it is nearly empty", () => {
    draw(robot("rover-01", { battery_v: 3 }));
    expect(within(tile("Battery")).getByText("3 V").className).not.toMatch(/warn|danger|live/);
  });

  it.each([
    ["ok", "text-live"], ["amber", "text-warn"], ["back", "text-warn"], ["lost", "text-danger"],
  ])("a link that is %s", (link, tone) => {
    draw(robot("rover-01", { link }));
    expect(tile("Link").querySelectorAll("p")[1].className).toContain(tone);
  });

  it("a word that is not in the list of the app needs a look, and never looks like a good link", () => {
    const status = robot("rover-01");
    status.link.value = "purple";
    draw(status);
    expect(within(tile("Link")).getByText("Purple").className).toContain("text-warn");
  });

  it.each([["synced", "text-live"], ["degraded", "text-warn"], ["unknown", "text-warn"]])("a clock that is %s", (clock, tone) => {
    draw(robot("rover-01", { clock }));
    expect(tile("Clock").querySelectorAll("p")[1].className).toContain(tone);
  });

  it("a physical stop that is on is an alarm; one that is not reported is never shown as off", () => {
    const { unmount } = draw(robot("mule-01"));
    expect(within(tile("Physical stop")).getByText("On").className).toContain("text-danger");
    unmount();
    draw(robot("mule-01", { e_stop: "unknown" }));
    expect(within(tile("Physical stop")).getByText("Unknown").className).toContain("text-warn");
    expect(screen.getByText("The robot does not say.")).toBeTruthy();
  });

  it("a thinking model turns warn and then danger at the margins of the shared pages", () => {
    const slow = margin("M-slow").start;
    const quiet = margin("M-quiet").start;
    const toneAt = (seconds) => {
      const { unmount } = draw(robot("rover-01", {}, { thinking_s: seconds }));
      const { className } = tile("Model is thinking").querySelectorAll("p")[1];
      unmount();
      return className;
    };
    expect(toneAt(slow)).not.toMatch(/warn|danger/);
    expect(toneAt(slow + 1)).toContain("text-warn");
    expect(toneAt(quiet + 1)).toContain("text-danger");
    draw(robot("rover-01"));
    expect(screen.queryByText("Model is thinking")).toBeNull();
  });

  it("the drone's hover time and its safety settings", () => {
    draw(robot("drone-01", { stop: "holding" }, { hover_left_s: 84, failsafes_fit: false }));
    expect(tile("Lands in").textContent).toContain("1 min 24 s");
    expect(screen.getByText("Safety settings do not fit. The drone does not fly.").className).toContain("text-danger");
  });

  it("safety settings that nobody sent are not reported, and a ground robot has none", () => {
    const { unmount } = draw(robot("drone-01"));
    expect(tile("Safety settings").textContent).toContain("not reported");
    unmount();
    draw(robot("rover-01"));
    expect(screen.queryByText("Safety settings")).toBeNull();
  });

  it("clean runs belong to a speed level", () => {
    const { unmount } = draw(robot("rover-01", {}, { clean_runs: 4, speed_level: "L1" }));
    expect(screen.getByText("4 clean runs at L1")).toBeTruthy();
    unmount();
    const { unmount: next } = draw(robot("rover-01", {}, { clean_runs: 1 }));
    expect(screen.getByText("1 clean run at a speed level that is not reported")).toBeTruthy();
    next();
    draw(robot("rover-01"));
    expect(tile("Clean runs").textContent).toContain("not reported");
  });
});

describe("the state of the robot", () => {
  it("an alarm says in words what it means", () => {
    draw(robot("rover-01", { stop: "not_held" }));
    expect(screen.getByText(means("gateway:stop_state", "not_held"))).toBeTruthy();
  });

  it("a simulated robot has the SIM tag", () => {
    const { unmount } = draw(robot("rover-01", { clock: "sim" }));
    expect(screen.getByText("SIM")).toBeTruthy();
    unmount();
    draw(robot("rover-01"));
    expect(screen.queryByText("SIM")).toBeNull();
  });

  it("a waiting question leads to the Mission tab", () => {
    draw(robot("rover-01"), { waiting: "Which box?" });
    const badge = screen.getByRole("link", { name: /Asks something/ });
    expect(badge.getAttribute("href")).toBe("#/mission");
    expect(badge.title).toBe("Which box?");
  });

  it("shows paused skills with the reason, and says when the Composer sent nothing", () => {
    const record = example("onboarding", "robot_record--rover-live");
    const { unmount } = draw(robot("rover-01"), { record });
    expect(screen.getByText("Pick is paused.").parentElement.textContent).toContain(record.paused[0].says);
    unmount();
    const { unmount: next } = draw(robot("rover-01"), { record: { ...record, paused: [], no_commands: "The join record has a gap." } });
    expect(screen.getByText(/Hive may only read this robot/).textContent).toContain("The join record has a gap.");
    next();
    draw(robot("rover-01"));
    expect(screen.getByText("Paused skills: not reported")).toBeTruthy();
  });
});

describe("the actions", () => {
  let sent;
  beforeEach(() => {
    sent = [];
    vi.stubGlobal("fetch", async (path, init) => {
      const body = JSON.parse(init.body);
      sent.push([path, body]);
      const answer = { ...example("gateway", "stop_answer--taken"), stop_id: body.stop_id };
      return { ok: true, status: 202, text: async () => JSON.stringify(answer) };
    });
  });
  afterEach(() => {
    closeStopRun();
    vi.unstubAllGlobals();
  });

  it("Stop this robot goes to this gateway only, also with old values", async () => {
    draw(robot("mule-01"), { stale: true });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Stop this robot" })));
    expect(sent).toHaveLength(1);
    expect(sent[0][0]).toBe("/api/gw/mule-01/stop");
    expect(checkPage(sent[0][1]).cause).toBe("robot_stop");
  });

  it("Drive by hand opens the page of the robot", () => {
    draw(robot("rover-01"));
    expect(screen.getByRole("link", { name: "Drive by hand" }).getAttribute("href")).toBe("#/fleet/rover-01");
  });

  it("Re-arm is there only for a stopped robot", () => {
    const { unmount } = draw(robot("rover-01", { stop: "none" }));
    expect(screen.queryByRole("button", { name: "Re-arm" })).toBeNull();
    unmount();
    draw(robot("rover-01"));
    fireEvent.click(screen.getByRole("button", { name: "Re-arm" }));
    expect(screen.getByRole("dialog", { name: "Re-arm rover-01" })).toBeTruthy();
  });

  it("a dialog that lost its stop does not open again by itself at the next stop", () => {
    const card = (status) => <RobotCard name="Sam" now={NOW} stale={false} status={status} />;
    const { rerender } = render(card(robot("rover-01")));
    fireEvent.click(screen.getByRole("button", { name: "Re-arm" }));
    rerender(card(robot("rover-01", { stop: "none" })));
    expect(screen.queryByRole("dialog")).toBeNull();
    rerender(card(robot("rover-01", { latch_epoch: 14 })));
    expect(screen.getByRole("button", { name: "Re-arm" })).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
  });

  it("Re-arm is gray with the reason while the physical stop is pressed, and while the values are old", () => {
    const { unmount } = draw(robot("mule-01"));
    expect(screen.getByRole("button", { name: "Re-arm" }).disabled).toBe(true);
    expect(screen.getByText(means("gateway:refusal", "physical_stop_pressed"))).toBeTruthy();
    unmount();
    draw(robot("rover-01"), { stale: true });
    expect(screen.getByRole("button", { name: "Re-arm" }).disabled).toBe(true);
    expect(screen.getByText("The values are old.")).toBeTruthy();
  });
});
