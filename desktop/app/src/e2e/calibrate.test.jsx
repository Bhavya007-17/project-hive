// @vitest-environment jsdom
// Calibration: a second person at the stop, a step by hand, a held move, a failed test, and the last approval.
import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { startApp } from "../../dev/testing/startApp.jsx";

let app = null;
afterEach(async () => {
  await app?.close();
  app = null;
});

const button = (name) => screen.getByRole("button", { name });
const mainText = () => document.getElementById("main").textContent;
const field = () => screen.findByLabelText("Person at the physical stop");
const sent = (end) => app.play.requests.filter(({ path }) => path.endsWith(end)).map(({ body }) => body);

async function rearmRover() {
  await app.go("#/fleet/rover-01");
  app.user.click(await screen.findByRole("button", { name: "Re-arm" }));
  const dialog = within(screen.getByRole("dialog"));
  app.user.click(dialog.getByLabelText("I looked at the robot"));
  app.user.click(dialog.getByRole("button", { name: "Re-arm rover-01" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  await app.go("#/composer/run/c7");
}

test("a move test needs a second name, a person's Done and a held button", async () => {
  app = await startApp({ hash: "#/composer/run/c7", onboarding: "calibrating", at: 10 });
  await field();
  await rearmRover();
  app.user.type(await field(), "Sam");
  expect(button("Start test").disabled).toBe(true);
  app.user.type(await field(), "Kim");
  app.user.click(button("Start test"));

  app.user.click(await screen.findByRole("button", { name: "Done" }));
  const move = await screen.findByRole("button", { name: "Hold to move" });
  app.user.hold(move);
  await waitFor(() => expect(sent("/api/gw/rover-01/manual")[0]).toMatchObject({ pressed: true, by: "Sam" }));
  await waitFor(() => expect(mainText()).toContain("2 of 4 tests have a result."), { timeout: 3000 });
  await waitFor(() => expect(sent("/api/gw/rover-01/manual").at(-1).pressed).toBe(false));
  expect(sent("/tests/base_motion")).toMatchObject([
    { command: "start", by: "Sam", watcher: "Kim" },
    { command: "done", step: 1 },
  ]);
});

test("Sam compares the measured version with the reviewed one, reads the failed test and approves", async () => {
  app = await startApp({ hash: "#/composer/run/c7", onboarding: "approving" });
  await screen.findByText("Compare rover-01 with its reviewed version");
  await waitFor(() => expect(mainText()).toContain("Pick: the test Pick box failed."));
  expect(screen.getByRole("row", { name: /Base speed 0\.3 m\/s 0\.2 m\/s/ })).toBeTruthy();
  app.user.click(await screen.findByRole("button", { name: "Approve version 2" }));
  await waitFor(() => expect(mainText()).toMatch(/Live as version 2/));
  const [decision] = sent("/approval");
  expect(decision).toMatchObject({ verdict: "approve", by: "Sam", versions: [{ robot_id: "rover-01", version: 2 }] });
});

test("a failed test can run again, with a reason", async () => {
  app = await startApp({ hash: "#/composer/run/c7", onboarding: "approving" });
  app.user.click(await screen.findByRole("button", { name: "Test again" }));
  app.user.click(screen.getByRole("checkbox", { name: /^Pick box/ }));
  app.user.type(screen.getByLabelText("Reason"), "The box slipped.");
  app.user.click(button("Run these tests again"));
  await screen.findByText("Calibrate rover-01");
  expect(sent("/approval")).toMatchObject([{ verdict: "test_again", tests: ["pick_box"], says: "The box slipped." }]);
});
