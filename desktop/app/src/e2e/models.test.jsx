// @vitest-environment jsdom
// The Models tab: one model for each job, its test, a model that fails its check, and the lock during a mission.
import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { startApp } from "../../dev/testing/startApp.jsx";

let app = null;
afterEach(async () => {
  await app?.close();
  app = null;
});

const JOB = "Decide";
const card = async (title) => within((await screen.findByRole("heading", { name: title })).closest("section, article"));
const mainText = () => document.getElementById("main").textContent;

test("before the first mission a model can be tested, and a model that fails its check does not replace the old one", async () => {
  app = await startApp({ hash: "#/models" });
  const decide = await card(JOB);
  expect(decide.getByText("present")).toBeTruthy();
  app.user.click(decide.getByRole("button", { name: "Test" }));
  await decide.findByText(/^Passed/);
  await waitFor(() => expect(decide.getByRole("button", { name: "Change" }).disabled).toBe(false));

  app.user.click(decide.getByRole("button", { name: "Change" }));
  app.user.type(decide.getByLabelText("Model"), "fails");
  app.user.click(decide.getByRole("button", { name: "Test and save" }));
  expect(await decide.findByText(/The service does not list this name/)).toBeTruthy();
  app.user.click(decide.getByRole("button", { name: "Cancel" }));
  expect(await decide.findByText("DeepSeek-V4.1-Flash-thinking-max")).toBeTruthy();
});

test("the models are locked while a mission runs, and open again when it is suspended", async () => {
  app = await startApp({ hash: "#/models", at: 1100, speed: 1 });
  const decide = await card(JOB);
  await waitFor(() => expect(decide.getByRole("button", { name: "Change" }).disabled).toBe(true));
  expect(decide.getByRole("button", { name: "Test" }).disabled).toBe(false);
  app.user.click(screen.getByRole("button", { name: "STOP ALL" }));
  await waitFor(() => expect(decide.getByRole("button", { name: "Change" }).disabled).toBe(false));
});

test("no field of the page asks for a key, and the page shows only that a key is there", async () => {
  app = await startApp({ hash: "#/models" });
  const decide = await card(JOB);
  app.user.click(decide.getByRole("button", { name: "Change" }));
  expect(decide.queryByLabelText(/^key/i)).toBeNull();
  expect(document.querySelector('input[type="password"]')).toBeNull();
  expect(mainText()).toContain("The key for it is added on the desktop, never here.");
  expect(mainText()).not.toMatch(/sk-|Bearer|gsk_/);
});
