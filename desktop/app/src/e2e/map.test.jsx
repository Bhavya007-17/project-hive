// @vitest-environment jsdom
// The Map tab: what was seen by whom, what is only predicted, and asking for a view.
import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { startApp } from "../../dev/testing/startApp.jsx";

let app = null;
afterEach(async () => {
  await app?.close();
  app = null;
});

const box = () => screen.findByRole("button", { name: /^box_17/ });

test("the box is red because the drone saw it, and a view of it can be asked for", async () => {
  app = await startApp({ hash: "#/map", at: 842 });
  expect(await screen.findByText("The 3D viewer is not installed on this computer")).toBeTruthy();
  app.user.click(await box());
  await waitFor(() => expect(document.getElementById("main").textContent).toContain("Color: red"));
  expect(screen.getAllByText(/seen by drone-01, stream color/).length).toBeGreaterThan(0);

  app.user.click(screen.getByRole("button", { name: "Ask for a view" }));
  const dialog = within(screen.getByRole("dialog", { name: "Ask for a view of box_17" }));
  app.user.click(dialog.getByRole("button", { name: "Show kept pictures" }));
  expect((await dialog.findAllByAltText(/Kept picture \d of box_17/)).length).toBeGreaterThan(0);
  expect(app.play.requests).toHaveLength(1);
  expect(app.play.requests[0]).toMatchObject({ path: "/api/exec/views", body: { target: "box_17", live: false, max_age_s: 60 } });
});

test("a box that nobody has seen on the deck yet is called predicted", async () => {
  app = await startApp({ hash: "#/map", at: 1132 });
  await waitFor(async () => expect((await box()).textContent).toContain("Predicted, not seen"));
  app.user.click(await box());
  await waitFor(() => expect(document.getElementById("main").textContent).toMatch(/On: mule-01\/deck\s*Predicted, not seen/));
});

test("without the live map feed the tab says so and keeps the last list", async () => {
  app = await startApp({ hash: "#/map", at: 842 });
  await box();
  app.play.setDown("door2", true);
  expect(await screen.findByText(/live map feed does not answer/i)).toBeTruthy();
  expect(await box()).toBeTruthy();
});
