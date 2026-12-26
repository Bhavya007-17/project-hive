// @vitest-environment jsdom
// The rail: one line for each robot, never fine when unknown, the rights and the repairs left.
import { render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { label, margin, values } from "../api/words.js";
import { fleetStatus, missionStateAt } from "../testing/fixtures.js";
import { RightRail } from "./RightRail.jsx";

vi.mock("../map/MiniMap.jsx", () => ({ MiniMap: ({ height }) => <div data-testid="map">{height}</div> }));

const ready = { stop: "none", mode: "agent" };
const show = (fleet, mission = missionStateAt(77), late = 0) => render(<RightRail fleet={fleet} mission={mission} now={(fleet?.sent_at ?? 0) + late} />);
const rover = () => within(screen.getByTestId("rail-rover-01"));

it("has the small map and one line for each robot with a way to the Fleet tab", () => {
  const fleet = fleetStatus({ "rover-01": ready });
  show(fleet);
  expect(screen.getByTestId("map").textContent).toBe("220");
  expect(screen.getAllByTestId(/^rail-/)).toHaveLength(fleet.robots.length);
  expect(rover().getByRole("link", { name: "rover-01" }).getAttribute("href")).toContain("rover-01");
  expect(rover().getByText("Mode: agent")).toBeTruthy();
});

const stops = values("gateway:stop_state").map((entry) => entry.value).filter((value) => value !== "none");
it.each(stops)("a stop that is %s is red and comes before the mode", (stop) => {
  show(fleetStatus({ "rover-01": { stop, mode: "agent" } }));
  const line = rover().getByText(`Stop: ${label("gateway:stop_state", stop).toLowerCase()}`);
  expect(line.className).toBe("text-danger");
  expect(rover().queryByText(/^Mode/)).toBeNull();
});

it.each(values("gateway:link_state").map((entry) => entry.value))("a link that is %s is green only when it is ok", (link) => {
  show(fleetStatus({ "rover-01": { ...ready, link } }));
  const line = rover().getByText(`Link: ${label("gateway:link_state", link).toLowerCase()}`);
  expect(line.className === "text-live").toBe(link === "ok");
});

it("never shows an unknown value as fine", () => {
  show(fleetStatus({ "rover-01": { stop: "unknown", mode: "unknown", link: "unknown" } }));
  expect(rover().getByText("Stop: unknown").className).toBe("text-warn");
  expect(rover().getByText("Link: unknown").className).toBe("text-warn");
});

it.each([
  [margin("M-slow").start - 1, "text-muted"],
  [margin("M-slow").start + 1, "text-warn"],
  [margin("M-quiet").start + 1, "text-danger"],
])("a robot that has thought for %s s is %s", (value, tone) => {
  const fleet = fleetStatus();
  fleet.robots.find((robot) => robot.robot_id === "rover-01").thinking_s = { value, from: "agent", seen_at: fleet.sent_at };
  show(fleet);
  expect(rover().getByText(/^Thinking/).className).toBe(tone);
});

it("shows the hover time left, and says when it is unknown", () => {
  const fleet = fleetStatus();
  const drone = fleet.robots.find((robot) => robot.robot_id === "drone-01");
  drone.hover_left_s = { value: 95, from: "gateway", seen_at: fleet.sent_at };
  const { unmount } = show(fleet);
  expect(screen.getByText("Can hover for 1 min 35 s more")).toBeTruthy();
  unmount();
  drone.hover_left_s.value = "unknown";
  drone.thinking_s = { value: "unknown", from: "gateway", seen_at: fleet.sent_at };
  show(fleet);
  expect(screen.getByText("Hover time left: unknown")).toBeTruthy();
  expect(screen.getByText("Thinking for an unknown time").className).toBe("text-warn");
});

it("marks a robot of the simulation", () => {
  const { container } = show(fleetStatus({ "rover-01": { clock: "sim" } }));
  expect(within(container).getAllByText(/sim/i).length).toBeGreaterThan(0);
});

it("says when the fleet service has not answered, and when its values are old", () => {
  const { unmount } = show(null);
  expect(screen.getByText("The fleet service has not answered yet.")).toBeTruthy();
  unmount();
  show(fleetStatus(), undefined, 40);
  expect(screen.getByText("Old values, last heard 40 s ago.")).toBeTruthy();
});

it("marks one robot whose own values are old while the fleet service still answers", () => {
  const fleet = fleetStatus({ "rover-01": ready });
  const robot = fleet.robots.find((entry) => entry.robot_id === "rover-01");
  for (const name of ["stop", "mode", "link"]) robot[name].seen_at = fleet.sent_at - 40;
  show(fleet);
  expect(rover().getByText("Old values, last heard 40 s ago.")).toBeTruthy();
  expect(screen.getByTestId("rail-rover-01").className).toContain("opacity-60");
  expect(screen.getAllByText(/^Old values/)).toHaveLength(1);
});

it("says what to do when there is no robot", () => {
  show({ ...fleetStatus(), robots: [] });
  expect(screen.getByText("No robot is approved yet. Add one in the Composer tab.")).toBeTruthy();
});

it("shows who holds the rights and the repairs left", () => {
  const grants = [
    { grant_id: "g1", resource: "motion", robot_id: "rover-01", holder: "a" },
    { grant_id: "g2", resource: "mule_deck", robot_id: "rover-01", holder: "a" },
  ];
  const { unmount } = show(fleetStatus(), { ...missionStateAt(77), grants, budgets_left: [{ margin: "M-budget-reorder", left: 2 }] });
  expect(screen.getByText("rover-01 has the right to move.")).toBeTruthy();
  expect(screen.getByText("rover-01 has the mule's deck.")).toBeTruthy();
  expect(screen.getByText(margin("M-budget-reorder").means).textContent).toContain("2");
  unmount();
  show(fleetStatus(), { ...missionStateAt(77), grants: undefined, budgets_left: undefined });
  expect(screen.getByText("Nobody.")).toBeTruthy();
  expect(screen.queryByText("Repairs left without asking")).toBeNull();
});

it("has no rights block before a mission", () => {
  show(fleetStatus(), missionStateAt(1));
  expect(screen.queryByText("Who holds the rights")).toBeNull();
});
