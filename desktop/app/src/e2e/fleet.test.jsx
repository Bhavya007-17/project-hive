// @vitest-environment jsdom
// The Fleet tab: why a robot stands still, re-arming one with a name and a look, and values that got old.
import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { startApp } from "../../dev/testing/startApp.jsx";

let app = null;
afterEach(async () => {
  await app?.close();
  app = null;
});

const main = () => within(document.getElementById("main"));
const card = async (id) => within((await main().findByRole("link", { name: id })).closest("article"));

test("three robots stand still, each with its reason, and the pressed physical stop keeps the mule gray", async () => {
  app = await startApp({ hash: "#/fleet", at: 10 });
  await main().findByText(/3 robots, 3 stopped/);
  const mule = await card("mule-01");
  expect(mule.getByText("Stopped: Physical stop")).toBeTruthy();
  expect(mule.getByRole("button", { name: "Re-arm" }).disabled).toBe(true);
  expect(mule.getByText("The red button is pressed, or the drone's kill switch is on.")).toBeTruthy();
});

test("the rover is re-armed only after a tick, with the name and the number of the stop that was seen", async () => {
  app = await startApp({ hash: "#/fleet", at: 10 });
  const rover = await card("rover-01");
  app.user.click(rover.getByRole("button", { name: "Re-arm" }));
  const dialog = within(screen.getByRole("dialog", { name: "Re-arm rover-01" }));
  const press = () => dialog.getByRole("button", { name: "Re-arm rover-01" });
  expect(press().disabled).toBe(true);
  app.user.click(dialog.getByLabelText("I looked at the robot"));
  app.user.click(press());
  await main().findByText(/3 robots, 2 stopped/);
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(app.play.requests).toHaveLength(1);
  expect(app.play.requests[0]).toMatchObject({
    path: "/api/gw/rover-01/rearm",
    body: { by: "Sam", latch_epoch: 12, looked_at_robot: true },
  });
});

test("STOP on one card stops that robot alone", async () => {
  app = await startApp({ hash: "#/fleet", at: 1100, speed: 1 });
  app.user.click((await card("mule-01")).getByRole("button", { name: /Stop this robot/ }));
  await main().findByText(/3 robots, 1 stopped/);
  expect(app.play.requests.map(({ path }) => path)).toEqual(["/api/gw/mule-01/stop"]);
});

test("without the fleet service the last values stay and are marked as old", async () => {
  app = await startApp({ hash: "#/fleet", at: 1100, speed: 1 });
  await card("rover-01");
  expect(main().queryByText(/values are old/)).toBeNull();
  app.play.setDown("fleet", true);
  await main().findByText(/The values are old\. Last heard/);
  await card("rover-01");
  app.play.setDown("fleet", false);
  await waitFor(() => expect(main().queryByText(/values are old/)).toBeNull());
});
