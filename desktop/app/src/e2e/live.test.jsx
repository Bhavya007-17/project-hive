// @vitest-environment jsdom
// The running mission: a failed grip that code repairs, a question to the lead, and going on after STOP ALL.
import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { means } from "../api/words.js";
import { startApp } from "../../dev/testing/startApp.jsx";

let app = null;
afterEach(async () => {
  await app?.close();
  app = null;
});

const button = (name) => screen.getByRole("button", { name });
const mainText = () => document.getElementById("main").textContent;

test("a failed grip is explained in words, repaired inside the approval, and waits for a person's Done", async () => {
  app = await startApp({ caseId: "grip-fails", at: 1000 });
  await screen.findByText("Applied inside your approval");
  expect(mainText()).toContain(means("executive:reason_code", "OBJECT_LOST"));
  await waitFor(() => expect(app.play.waitingFor()?.path).toMatch(/steps\/t20\/done$/));

  app.user.click(await screen.findByRole("button", { name: "Done" }));
  await waitFor(() => expect(app.play.state().tasks.find((task) => task.task_id === "t20").state).toBe("done"));
  await waitFor(() => expect(screen.queryByRole("button", { name: "Done" })).toBeNull());
  expect(app.play.requests.at(-1).body.operator_name).toBe("Sam");
});

test("a question to the lead: an answer that cannot be used keeps its words, and End closes the mission with its list", async () => {
  app = await startApp({ caseId: "box-not-on-deck", at: 1100 });
  await screen.findByText("The Executive asks");
  expect(mainText()).toContain("Please look where the box is.");
  const field = screen.getByLabelText("Write what you see or what to do");
  app.user.type(field, "The box lies beside the mule.");
  app.user.click(button("Send the answer"));
  await screen.findByText(/It cannot plan again/);
  expect(app.play.requests.at(-1)).toMatchObject({ path: "/api/exec/mission/messages", body: { words: "The box lies beside the mule." } });
  expect(field.value).toBe("The box lies beside the mule.");

  app.user.click(button("End the mission"));
  app.user.click(button("Yes, end it"));
  await screen.findByText("The mission is over");
  expect(screen.getByText("End checklist")).toBeTruthy();
  expect(mainText()).toContain("Needs person");
});

test("after STOP ALL a person looks at each robot, re-arms it, and resumes the mission", async () => {
  app = await startApp({ at: 1100, speed: 1 });
  await within(document.querySelector("header")).findByText("SIM");
  app.user.click(button("STOP ALL"));
  await screen.findByText("The mission is suspended");
  expect(button("Resume").disabled).toBe(true);
  await waitFor(() => expect(app.play.fleet().robots.every((robot) => robot.stop.value === "confirmed")).toBe(true));

  await app.go("#/fleet");
  for (const id of ["rover-01", "mule-01", "drone-01"]) {
    const card = within(document.getElementById("main")).getByRole("link", { name: id }).closest("article");
    const rearm = () => within(card).getByRole("button", { name: "Re-arm" });
    await waitFor(() => expect(rearm().disabled).toBe(false));
    app.user.click(rearm());
    const dialog = within(screen.getByRole("dialog", { name: `Re-arm ${id}` }));
    app.user.click(dialog.getByLabelText("I looked at the robot"));
    app.user.click(dialog.getByRole("button", { name: `Re-arm ${id}` }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  }
  expect(app.play.state().state).toBe("suspended");

  await app.go("#/mission");
  await waitFor(() => expect(button("Resume").disabled).toBe(false));
  app.user.click(button("Resume"));
  await waitFor(() => expect(screen.queryByText("The mission is suspended")).toBeNull());
  expect(app.play.state().state).toBe("executing");
});

test("after a stop during the search, Resume waits for the drone although a battery change comes later, and never for the mule", async () => {
  app = await startApp({ at: 500, speed: 1 }); // the drone flies its search; its battery change (t9) and the mule (t10) come later
  await within(document.querySelector("header")).findByText("SIM");
  app.user.click(button("STOP ALL"));
  await screen.findByText("The mission is suspended");
  await waitFor(() => expect(app.play.fleet().robots.every((robot) => ["confirmed", "holding"].includes(robot.stop.value))).toBe(true));
  const notReady = () => screen.getByRole("list", { name: "Robots that are not ready" }).textContent;
  await waitFor(() => expect(notReady()).toContain("drone-01"));
  expect(notReady()).toContain("rover-01");
  expect(notReady()).not.toContain("mule-01");
  expect(screen.queryByText("Loading the mule")).toBeNull();
  expect(mainText()).not.toMatch(/T1[3-5] interrupted/);

  await app.go("#/fleet");
  const rover = (await within(document.getElementById("main")).findByRole("link", { name: "rover-01" })).closest("article");
  app.user.click(within(rover).getByRole("button", { name: "Re-arm" }));
  const dialog = within(screen.getByRole("dialog", { name: "Re-arm rover-01" }));
  app.user.click(dialog.getByLabelText("I looked at the robot"));
  app.user.click(dialog.getByRole("button", { name: "Re-arm rover-01" }));
  await waitFor(() => expect(app.play.fleet().robots.find((robot) => robot.robot_id === "rover-01").stop.value).toBe("none"));
  await app.go("#/mission");
  await waitFor(() => expect(notReady()).not.toContain("rover-01"));
  expect(notReady()).toContain("drone-01");
  expect(button("Resume").disabled).toBe(true);
});
