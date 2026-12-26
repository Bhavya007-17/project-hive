// @vitest-environment jsdom
// Tests that a calibration step moves only while its button is held, and that every end of the step ends the hold.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { RequestError } from "../api/request.js";
import { setName } from "../api/session.js";
import { useHold } from "../manual/useHold.js";
import { example } from "../testing/fixtures.js";
import { HoldStep } from "./HoldStep.jsx";

const world = vi.hoisted(() => ({ bodies: [], moving: null, refuse: null }));

vi.mock("../api/gateway.js", () => {
  const take = (robotId, body) => {
    world.bodies.push({ robotId, body });
    if (body.pressed) world.moving = { robotId, button: body.button, hold: body.hold_id };
    else if (world.moving?.hold === body.hold_id) world.moving = null;
  };
  return {
    postHold: async (robotId, body) => {
      if (world.refuse) throw world.refuse;
      take(robotId, body);
      return { accepted: true };
    },
    beaconHold: (robotId, body) => {
      take(robotId, body);
      return true;
    },
  };
});
vi.mock("../stop/useStop.js", () => ({ onStop: () => () => {} }));
vi.mock("../fleet/fleetModel.js", () => ({ noteRefusal: () => {} }));

const run = example("onboarding", "onboarding_run--button-held");
const step = example("onboarding", "test_plan--rover").tests[1].steps[1];
const nextRun = { ...run, now: { ...run.now, step: 3, hold_button: "c7-base_motion-1-3" } };

function Screen(props) {
  const hold = useHold();
  return <HoldStep hold={hold} run={run} step={step} {...props} />;
}

const button = () => screen.getByRole("button", { name: "Hold to move" });
const press = () => fireEvent.pointerDown(button(), { button: 0, buttons: 1, pointerId: 1, isPrimary: true });
const later = (ms) => act(() => vi.advanceTimersByTimeAsync(ms));

beforeEach(() => {
  vi.useFakeTimers();
  Object.assign(world, { bodies: [], moving: null, refuse: null });
  setName("Sam");
});

it("sends the button of the step to the gateway of the robot while it is held", async () => {
  render(<Screen />);
  expect(screen.getByRole("heading", { name: "Drive 0.2 m forward at 0.1 m/s" })).toBeTruthy();
  expect(screen.getByText("It ends after 0.25 m or 5 s at the latest.")).toBeTruthy();
  expect(screen.getByText("The robot moves only while you hold the button.")).toBeTruthy();
  press();
  await later(600);
  expect(world.moving).toMatchObject({ robotId: "rover-01", button: run.now.hold_button });
  expect(button().getAttribute("aria-pressed")).toBe("true");
  fireEvent.pointerUp(button(), { pointerId: 1 });
  await later(600);
  expect(world.moving).toBeNull();
  for (const { body } of world.bodies) checkPage(body);
  expect(world.bodies.at(-1).body.pressed).toBe(false);
});

it("sends the hold to the robot under test when that is another one", async () => {
  render(<Screen robotId="mule-01" />);
  press();
  await later(10);
  expect(world.moving.robotId).toBe("mule-01");
});

it("ends the hold when the next step comes, which needs a press of its own", async () => {
  const { rerender } = render(<Screen />);
  press();
  await later(300);
  rerender(<Screen run={nextRun} />);
  await later(600);
  expect(world.moving).toBeNull();
  press();
  await later(10);
  expect(world.moving.button).toBe("c7-base_motion-1-3");
});

it("ends the hold and gives the reason when the step gets blocked", async () => {
  const { rerender } = render(<Screen />);
  press();
  await later(300);
  rerender(<Screen blocked="Stopped. Re-arm it first." />);
  await later(600);
  expect(world.moving).toBeNull();
  expect(button().disabled).toBe(true);
  expect(screen.getByRole("status").textContent).toBe("Stopped. Re-arm it first.");
});

it("ends the hold when the card goes away", async () => {
  const { unmount } = render(<Screen />);
  press();
  await later(300);
  unmount();
  await later(600);
  expect(world.moving).toBeNull();
});

it("shows the words of a refusal under the button", async () => {
  world.refuse = new RequestError({ kind: "refused", status: 409, service: "rover-01", code: "latched", words: "The robot is stopped." });
  render(<Screen />);
  press();
  await later(10);
  expect(screen.getByRole("alert").textContent).toContain("The robot is stopped.");
  expect(button().getAttribute("aria-pressed")).toBe("false");
});

it("shows no refusal of another robot", async () => {
  world.refuse = new RequestError({ kind: "refused", status: 409, service: "rover-01", code: "latched", words: "The robot is stopped." });
  const { rerender } = render(<Screen />);
  press();
  await later(10);
  rerender(<Screen robotId="mule-01" />);
  expect(screen.queryByRole("alert")).toBeNull();
});

it("draws nothing for a step without a held button", () => {
  const { container } = render(<Screen run={{ ...run, now: { test_id: "base_motion", step: 1 } }} />);
  expect(container.textContent).toBe("");
});
