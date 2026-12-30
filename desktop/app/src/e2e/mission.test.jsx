// @vitest-environment jsdom
// From a typed goal to a running mission: the plan, a second person at the physical stop, and the approval.
import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { startApp } from "../../dev/testing/startApp.jsx";

let app = null;
afterEach(async () => {
  await app?.close();
  app = null;
});

const button = (name) => screen.getByRole("button", { name });
const APPROVAL = "/api/exec/mission/approval";
const approvals = () => app.play.requests.filter(({ path }) => path === APPROVAL);
const planShown = () => screen.findByText("Waits for your approval");

test("a typed goal becomes a plan, and it runs after Sam names Kim at the physical stop", async () => {
  app = await startApp();
  app.user.type(await screen.findByLabelText("Goal for the fleet"), "Bring the red box to home base.");
  await waitFor(() => expect(button("Send goal").disabled).toBe(false));
  app.user.click(button("Send goal"));
  await planShown();
  expect(app.play.requests[0]).toMatchObject({ method: "POST", path: "/api/exec/missions", body: { words: "Bring the red box to home base." } });

  const { digest, plan_version } = app.play.state().plan;
  expect(button("Approve plan").disabled).toBe(true);
  expect(screen.getByText("Name the person at the physical stop first.")).toBeTruthy();
  app.user.type(screen.getByLabelText("Who stands at the physical stop?"), "Kim");
  app.user.click(button("Approve plan"));

  await waitFor(() => expect(screen.getByTestId("mission-pill").textContent).toMatch(/^m12, Executing/));
  expect(await screen.findByText("Approved by Sam.", { exact: false })).toBeTruthy();
  expect(approvals()).toHaveLength(1);
  expect(approvals()[0].body).toMatchObject({ decision: "approve", operator_name: "Sam", watcher_name: "Kim", digest, plan_version });
  expect(app.play.state().state).toBe("executing");
});

test("after the approval the app names the robots that are still stopped, and the first task starts when both are re-armed", async () => {
  app = await startApp({ at: 153 });
  await screen.findByText("Robots are still stopped");
  const names = () => within(screen.getByRole("list", { name: "Robots that are not ready" })).getAllByRole("listitem").map((row) => row.textContent.slice(0, 8));
  expect(names()).toEqual(["rover-01", "drone-01"]);

  await app.go("#/fleet");
  for (const id of ["rover-01", "drone-01"]) {
    const card = (await within(document.getElementById("main")).findByRole("link", { name: id })).closest("article");
    await waitFor(() => expect(within(card).getByRole("button", { name: "Re-arm" }).disabled).toBe(false));
    app.user.click(within(card).getByRole("button", { name: "Re-arm" }));
    const dialog = within(screen.getByRole("dialog", { name: `Re-arm ${id}` }));
    app.user.click(dialog.getByLabelText("I looked at the robot"));
    app.user.click(dialog.getByRole("button", { name: `Re-arm ${id}` }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  }
  await app.go("#/mission");
  await waitFor(() => expect(app.play.state().tasks.find((task) => task.task_id === "t1").state).toBe("running"));
  await waitFor(() => expect(screen.queryByText(/still stopped/)).toBeNull());
});

test("when the plan changed in the meantime, the approval says so and does not offer the old plan again", async () => {
  app = await startApp({ at: 100 });
  await planShown();
  const words = "The plan changed. Version 2 is valid now.";
  app.play.refuseNext(APPROVAL, { schema: "hive.exec_refusal/v1", refusal: "plan_changed", words, plan_version: 2 });
  app.user.type(screen.getByLabelText("Who stands at the physical stop?"), "Kim");
  app.user.click(button("Approve plan"));
  expect(await screen.findByText(words, { exact: false })).toBeTruthy();
  expect(screen.getByText("The new plan comes as a new card.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Approve plan" })).toBeNull();
  expect(app.play.state().state).toBe("awaiting_approval");
});

test("a person ends a mission, and only after a second question", async () => {
  app = await startApp({ at: 200, speed: 1 });
  app.user.click(await screen.findByRole("button", { name: "End the mission" }));
  expect(app.play.state().state).toBe("executing");
  app.user.click(button("Yes, end it"));
  expect(await screen.findByText("The mission is over")).toBeTruthy();
  expect(app.play.state().end.reason).toBe("ended_by_lead");
});
