// @vitest-environment jsdom
// The Composer tab: from the set-up to the approval of the review, and the page of a robot that is live.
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
const reviews = () => app.play.requests.filter(({ path }) => path === "/api/composer/runs/c7/review").map(({ body }) => body);

async function answerTheQuestion() {
  const question = await screen.findByRole("group", { name: "Is the topic /grip the command input of the gripper?" });
  app.user.click(within(question).getByRole("button", { name: "Confirm" }));
  app.user.click(button("Send my answers"));
}

test("Sam picks the set-up, answers the open question and approves the review", async () => {
  app = await startApp({ hash: "#/composer" });
  app.user.click((await screen.findAllByRole("link", { name: /Open run c7|run c7/ }))[0]);
  await app.go("#/composer/run/c7");
  app.user.click(await screen.findByRole("button", { name: "bringup.launch.py use_arm:=true" }));
  expect((await screen.findByRole("button", { name: "Approve" })).disabled).toBe(true);
  expect(screen.getByText("Answer the open questions first.")).toBeTruthy();
  await answerTheQuestion();
  await waitFor(() => expect(button("Approve").disabled).toBe(false));
  app.user.click(button("Approve"));
  await screen.findByText("Calibrate rover-01");
  const [change, approve] = reviews();
  expect(change).toMatchObject({ verdict: "change", by: "Sam", answers: [{ answer: "confirm" }] });
  expect(approve).toMatchObject({ verdict: "approve", by: "Sam" });
  expect(approve.bundle_hash).not.toBe(change.bundle_hash);
});

test("a review that became old is refused, and the person reads why", async () => {
  app = await startApp({ hash: "#/composer/run/c7", onboarding: "reviewing" });
  const says = "The files were read again since.";
  app.play.refuseNext("/api/composer/runs/c7/review", { schema: "hive.composer_refusal/v1", code: "stale_hash", says });
  await answerTheQuestion();
  expect(await screen.findByText("The bundle changed. Here is the new one.")).toBeTruthy();
  expect(button("Approve").disabled).toBe(true);
});

test("the page of a live robot lists what is missing and who approved it, and shows no secret", async () => {
  app = await startApp({ hash: "#/composer/robot/rover-01" });
  expect(await screen.findByText("Where the LiDAR sits must be measured from the floor and from motion.")).toBeTruthy();
  await waitFor(() => expect(mainText()).toContain("Sam approved version 1"));
  expect(mainText()).not.toMatch(/api_key|password\s*[:=]|secret\s*[:=]/i);
});
