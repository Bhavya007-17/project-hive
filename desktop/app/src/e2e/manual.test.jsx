// @vitest-environment jsdom
// Driving by hand: hold to move, let go to stop, the camera picture, and a robot that the safety pilot holds.
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import { startApp } from "../../dev/testing/startApp.jsx";

let app = null;
afterEach(async () => {
  await app?.close();
  app = null;
});

const button = (name) => screen.getByRole("button", { name });
const holds = () => app.play.requests.filter(({ path }) => path === "/api/gw/rover-01/manual").map(({ body }) => body);

async function openArmedRover() {
  app = await startApp({ hash: "#/fleet/rover-01", at: 10 });
  app.user.click(await screen.findByRole("button", { name: "Re-arm" }));
  const dialog = within(screen.getByRole("dialog"));
  app.user.click(dialog.getByLabelText("I looked at the robot"));
  app.user.click(dialog.getByRole("button", { name: "Re-arm rover-01" }));
  await waitFor(() => expect(button("Forward").disabled).toBe(false));
}

test("the rover drives while Forward is held, with one hold id, and stops when it is let go", async () => {
  await openArmedRover();
  expect(await screen.findByAltText(/Camera picture of \/rover_01\/wrist/)).toBeTruthy();
  app.user.hold(button("Forward"));
  await waitFor(() => expect(holds().length).toBeGreaterThanOrEqual(3));
  const [first, ...rest] = holds();
  expect(first).toMatchObject({ button: "drive_forward", pressed: true, by: "Sam" });
  expect(rest.every((body) => body.hold_id === first.hold_id && body.pressed)).toBe(true);
  expect(app.play.fleet().robots.find((robot) => robot.robot_id === "rover-01").mode.value).toBe("manual");

  app.user.release(button("Forward"));
  await waitFor(() => expect(holds().at(-1)).toMatchObject({ hold_id: first.hold_id, pressed: false }));
  expect(screen.getByText("No button is held.")).toBeTruthy();

  app.user.click(await waitFor(() => screen.getByRole("button", { name: "Hand back to the agent" })));
  await screen.findByText("The agent may drive this robot already.");
});

test("a window that loses the focus lets go of the button", async () => {
  await openArmedRover();
  app.user.hold(button("Turn left"));
  await waitFor(() => expect(holds().length).toBeGreaterThanOrEqual(1));
  fireEvent.blur(window);
  await waitFor(() => expect(holds().at(-1)).toMatchObject({ button: "turn_left", pressed: false }));
  const sent = holds().length;
  expect(screen.getByText("No button is held.")).toBeTruthy();
  expect(holds()).toHaveLength(sent);
});

test("while the safety pilot has control the buttons do nothing, and Sam hands the drone back after it", async () => {
  app = await startApp({ hash: "#/fleet/drone-01", caseId: "pilot-takes-over", at: 1180 });
  await screen.findByText("Press this only after the pilot has let go.");
  const forward = await screen.findByRole("button", { name: "Forward" });
  app.user.hold(forward);
  app.user.release(forward);
  expect(app.play.requests).toEqual([]);
  await waitFor(() => expect(app.play.waitingFor()?.method).toBe("PUT"));
  app.user.click(button("Hand back to the agent"));
  await screen.findByText("The agent may drive this robot already.");
  expect(app.play.requests).toMatchObject([{ method: "PUT", path: "/api/gw/drone-01/mode", body: { mode: "agent", by: "Sam" } }]);
});
