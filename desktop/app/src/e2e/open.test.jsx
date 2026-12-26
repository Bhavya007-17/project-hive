// @vitest-environment jsdom
// Opening the app, moving between its tabs, and STOP ALL from every one of them, against the real play server.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { startApp } from "../../dev/testing/startApp.jsx";
import { getName } from "../api/session.js";

const ROBOTS = ["rover-01", "mule-01", "drone-01"];
// The tests below stop the fleet from the Mission tab.
const OTHER_TABS = ["#/fleet", "#/map", "#/composer", "#/models"];

let app = null;
afterEach(async () => {
  await app?.close();
  app = null;
});

const button = (name) => screen.getByRole("button", { name });
const connected = () => within(document.querySelector("header")).findByText("SIM");
const line = (robot) => screen.getByTestId(`stop-line-${robot}`).textContent;
const stopsSent = () => app.play.requests.filter(({ path }) => path.endsWith("/stop"));
const mainText = () => document.getElementById("main").textContent;

test("opens on Mission, asks the name first, and marks every tab as a simulation", async () => {
  app = await startApp({ name: null, hash: "" });
  const dialog = screen.getByRole("dialog", { name: "Who is at the controls?" });
  app.user.type(within(dialog).getByLabelText("Your name"), "Kim");
  app.user.click(within(dialog).getByRole("button", { name: "Go on" }));
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(getName()).toBe("Kim");
  expect(button("Mission").getAttribute("aria-current")).toBe("page");
  await connected();
  expect(button("Kim")).toBeTruthy();
});

test("the address keeps the tab", async () => {
  app = await startApp({ hash: "#/map" });
  expect(button("Map").getAttribute("aria-current")).toBe("page");
  app.user.click(button("Fleet"));
  await waitFor(() => expect(button("Fleet").getAttribute("aria-current")).toBe("page"));
  expect(window.location.hash).toBe("#/fleet");
  await app.go("#/fleet/rover-01");
  expect(button("Fleet").getAttribute("aria-current")).toBe("page");
  expect(mainText()).toContain("rover-01");
});

test.each(OTHER_TABS)("STOP ALL on %s stops all three robots and says so only after each gateway confirmed it", async (hash) => {
  app = await startApp({ hash, at: 1100, speed: 1 });
  await connected();
  app.user.click(button("STOP ALL"));
  for (const robot of ROBOTS) expect(line(robot)).not.toContain("confirmed");
  await waitFor(() => {
    for (const robot of ROBOTS) expect(line(robot)).toMatch(/\(confirmed\)$/);
  });
  const sent = stopsSent();
  expect(new Set(sent.map(({ path }) => path))).toEqual(new Set(ROBOTS.map((id) => `/api/gw/${id}/stop`)));
  expect(new Set(sent.map(({ body }) => body.stop_id)).size).toBe(1);
  expect(sent.every(({ body }) => body.cause === "stop_all" && body.by === "Sam")).toBe(true);
});

test("Escape is STOP ALL, also while the person types", async () => {
  app = await startApp({ at: 1100, speed: 1 });
  await connected();
  app.user.click(button("Sam"));
  expect(document.activeElement).toBe(screen.getByLabelText("Your name"));
  fireEvent.keyDown(document.activeElement, { key: "Escape" });
  await waitFor(() => expect(line("mule-01")).toContain("stopped (confirmed)"));
  expect(app.play.state()).toMatchObject({ state: "suspended", suspend_cause: "stop_all" });
});

test("with the Executive and the fleet service down, the stops still go out and nothing is called stopped", async () => {
  app = await startApp({ at: 1100, speed: 1 });
  await connected();
  app.play.setDown("exec", true);
  app.play.setDown("fleet", true);
  await waitFor(() => expect(screen.getByTestId("live-list").textContent).toContain("The fleet service does not answer."));
  app.user.click(button("STOP ALL"));
  await waitFor(() => {
    for (const robot of ROBOTS) expect(line(robot)).toContain("stop received");
  });
  expect(app.play.fleet().robots.every((robot) => robot.stop.value !== "none")).toBe(true);
  for (const robot of ROBOTS) expect(line(robot)).not.toContain("stopped");
});

test("a gateway that does not answer is asked again and again, and its line says to use the physical stop", async () => {
  app = await startApp();
  await connected();
  app.play.setDown("mule-01", true);
  app.user.click(button("STOP ALL"));
  await waitFor(() => expect(line("mule-01")).toContain("no answer, still sending. Use the physical stop."), { timeout: 3000 });
  expect(stopsSent().filter(({ path }) => path.includes("mule-01")).length).toBeGreaterThan(3);
  app.play.setDown("mule-01", false);
  await waitFor(() => expect(line("mule-01")).toContain("stopped (confirmed)"), { timeout: 3000 });
  expect(app.play.fleet().robots.find((robot) => robot.robot_id === "mule-01").stop.value).not.toBe("none");
});

test("closing the app ends every timer, also in the middle of a stop", async () => {
  const timers = () => process.getActiveResourcesInfo().filter((name) => name === "Timeout").length;
  const before = timers();
  app = await startApp();
  await connected();
  app.play.setDown("mule-01", true);
  app.user.click(button("STOP ALL"));
  expect(timers()).toBeGreaterThan(before);
  await app.close();
  app = null;
  expect(timers()).toBeLessThanOrEqual(before);
});
