// @vitest-environment jsdom
// Tests the pad with the real packages: which buttons it draws, why they are grey, and driving with the keyboard.
import { useState } from "react";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { example, fleetStatus } from "../testing/fixtures.js";
import { ButtonPad } from "./ButtonPad.jsx";

function world(robotId, fields = {}) {
  const pkg = example("package", `package--${robotId}`);
  for (const control of pkg.remote_control.controls) control.passed = true;
  const status = fleetStatus({ [robotId]: { stop: "none", ...fields } }).robots.find((r) => r.robot_id === robotId);
  return { pkg, status };
}

let log;
/* Holds one button like useHold does, without a gateway. */
function Pad({ children, ...props }) {
  const [held, setHeld] = useState(null);
  const hold = {
    held,
    press: (robotId, button) => {
      log.push(`press ${robotId} ${button}`);
      setHeld({ robotId, button });
    },
    release: () => {
      if (held) log.push(`release ${held.button}`);
      setHeld(null);
    },
  };
  return (
    <>
      <ButtonPad {...props} hold={hold} />
      {children}
    </>
  );
}

const key = (type, name, more = {}) => fireEvent[type](document.activeElement ?? document.body, { key: name, ...more });
const button = (name) => screen.getByRole("button", { name });

beforeEach(() => {
  log = [];
  setName("Sam");
});
afterEach(() => vi.restoreAllMocks());

describe("the buttons", () => {
  it("draws every entry of the rover's list once, in its groups", () => {
    const { pkg, status } = world("rover-01");
    render(<Pad pkg={pkg} status={status} />);
    const controls = pkg.remote_control.controls;
    expect(screen.getAllByRole("button")).toHaveLength(controls.length);
    for (const control of controls) expect(button(control.label).disabled).toBe(false);
    expect(within(screen.getByRole("group", { name: "Drive" })).getAllByRole("button")).toHaveLength(4);
    expect(within(screen.getByRole("group", { name: "Arm" })).getAllByRole("button")).toHaveLength(10);
    expect(screen.queryByRole("group", { name: "Height" })).toBeNull();
  });

  it("draws the drone's height buttons, and says the fixed speed and what a release does", () => {
    const { pkg, status } = world("drone-01");
    render(<Pad large pkg={pkg} status={status} />);
    expect(within(screen.getByRole("group", { name: "Height" })).getAllByRole("button")).toHaveLength(4);
    const forward = pkg.remote_control.controls.find((c) => c.id === "fly_forward");
    expect(button(forward.label).title).toMatch(/m\/s\. On release: /);
  });

  it("holds the button of a pointer and shows which one is down", () => {
    const { pkg, status } = world("rover-01");
    render(<Pad pkg={pkg} status={status} />);
    const open = pkg.remote_control.controls.find((c) => c.id === "gripper_open");
    fireEvent.pointerDown(button(open.label), { button: 0, buttons: 1, pointerId: 1 });
    expect(button(open.label).getAttribute("aria-pressed")).toBe("true");
    expect(screen.getAllByRole("button", { pressed: true })).toHaveLength(1);
    fireEvent.pointerUp(button(open.label), { pointerId: 1 });
    expect(log).toEqual(["press rover-01 gripper_open", "release gripper_open"]);
  });

  it("says a common reason once", () => {
    const { pkg, status } = world("rover-01", { stop: "confirmed" });
    render(<Pad pkg={pkg} status={status} />);
    expect(screen.getAllByRole("status").map((p) => p.textContent)).toEqual(["Stopped. Re-arm it first."]);
    for (const b of screen.getAllByRole("button")) expect(b.disabled).toBe(true);
  });

  it("names the buttons whose own test has not passed, and leaves the others on", () => {
    const { pkg, status } = world("mule-01");
    const back = pkg.remote_control.controls.find((c) => c.id === "drive_back");
    back.passed = false;
    render(<Pad pkg={pkg} status={status} />);
    expect(screen.getByRole("status").textContent).toBe(`${back.label}: Its slow test has not passed yet.`);
    expect(screen.getAllByRole("button").filter((b) => b.disabled)).toHaveLength(1);
  });

  it("has a text for no package and for an empty list", () => {
    const { pkg, status } = world("mule-01");
    const { rerender } = render(<Pad pkg={null} status={status} />);
    expect(screen.getByText("The robot's button list is not loaded.")).toBeTruthy();
    pkg.remote_control.controls = [];
    rerender(<Pad pkg={pkg} status={status} />);
    expect(screen.getByText("This robot has no buttons for driving by hand.")).toBeTruthy();
  });
});

describe("the keyboard", () => {
  const draw = (robotId = "rover-01", fields, children) => {
    const { pkg, status } = world(robotId, fields);
    const view = render(
      <Pad pkg={pkg} status={status}>
        {children}
      </Pad>,
    );
    return { ...view, pkg, status };
  };

  it("drives while the key is down", () => {
    draw();
    key("keyDown", "w");
    key("keyDown", "w", { repeat: true });
    expect(log).toEqual(["press rover-01 drive_forward"]);
    key("keyUp", "w");
    expect(log).toEqual(["press rover-01 drive_forward", "release drive_forward"]);
  });

  it("flies the drone with the arrows, and does not scroll the page", () => {
    draw("drone-01");
    expect(key("keyDown", "ArrowLeft")).toBe(false);
    key("keyUp", "ArrowLeft");
    expect(log).toEqual(["press drone-01 fly_left", "release fly_left"]);
  });

  it("hears the release when Shift changed the letter in between", () => {
    draw();
    key("keyDown", "w");
    key("keyUp", "W");
    expect(log.at(-1)).toBe("release drive_forward");
  });

  it("Space lets go of whatever is held", () => {
    const { pkg } = draw();
    key("keyDown", "a");
    key("keyDown", " ");
    expect(log).toEqual(["press rover-01 turn_left", "release turn_left"]);
    const forward = pkg.remote_control.controls.find((c) => c.id === "drive_forward").label;
    fireEvent.pointerDown(button(forward), { button: 0, buttons: 1, pointerId: 1 });
    fireEvent.keyDown(document.body, { key: " " });
    expect(log.at(-1)).toBe("release drive_forward");
  });

  it.each([
    ["Alt", { altKey: true }],
    ["Control", { ctrlKey: true }],
    ["Meta", { metaKey: true }],
  ])("%s lets go, because the browser may not report the key release after it", (name, more) => {
    draw();
    key("keyDown", "w");
    key("keyDown", name, more);
    expect(log.at(-1)).toBe("release drive_forward");
  });

  it("starts nothing for a repeat, a key with Ctrl, or a grey button", () => {
    const { rerender, pkg } = draw();
    key("keyDown", "w", { repeat: true });
    key("keyDown", "s", { ctrlKey: true });
    rerender(<Pad pkg={pkg} status={world("rover-01", { stop: "confirmed" }).status} />);
    key("keyDown", "w");
    expect(log).toEqual([]);
  });

  it("starts nothing while somebody types, with no dialog on the page", () => {
    draw("rover-01", {}, (
      <>
        <input aria-label="Name" />
        <textarea aria-label="Goal" />
        <select aria-label="Camera" />
        <div aria-label="Note" contentEditable="true" suppressContentEditableWarning />
      </>
    ));
    for (const field of ["Name", "Goal", "Camera", "Note"]) fireEvent.keyDown(screen.getByLabelText(field), { key: "w" });
    expect(log).toEqual([]);
    fireEvent.keyDown(document.body, { key: "w" });
    expect(log).toEqual(["press rover-01 drive_forward"]);
  });

  it("starts nothing while a dialog is open", () => {
    draw("rover-01", {}, <div aria-modal="true" role="dialog" />);
    fireEvent.keyDown(document.body, { key: "w" });
    expect(log).toEqual([]);
  });

  it("starts nothing for a key that another part of the page has taken", () => {
    draw();
    const take = (event) => event.preventDefault();
    document.body.addEventListener("keydown", take);
    fireEvent.keyDown(document.body, { key: "w" });
    document.body.removeEventListener("keydown", take);
    expect(log).toEqual([]);
  });

  it("keeps the hold when another key goes up", () => {
    draw();
    key("keyDown", "w");
    key("keyUp", "a");
    key("keyUp", "Shift");
    expect(log).toEqual(["press rover-01 drive_forward"]);
  });

  it("does not show a button as down that is held on another robot", () => {
    const { pkg, status } = world("rover-01", { stop: "confirmed" });
    const hold = { held: { robotId: "mule-01", button: "drive_forward" }, press: () => {}, release: () => log.push("release") };
    render(<ButtonPad hold={hold} pkg={pkg} status={status} />);
    expect(screen.queryAllByRole("button", { pressed: true })).toEqual([]);
    expect(log).toEqual([]);
  });

  it("lets go when the pilot takes over while a key is down", () => {
    const { rerender, pkg } = draw();
    key("keyDown", "w");
    rerender(<Pad pkg={pkg} status={world("rover-01", { mode: "pilot" }).status} />);
    expect(log).toEqual(["press rover-01 drive_forward", "release drive_forward"]);
  });

  it("lets go when the pad goes away, and hears no key after it", () => {
    const { unmount } = draw();
    key("keyDown", "w");
    act(() => unmount());
    expect(log.at(-1)).toBe("release drive_forward");
    const length = log.length;
    fireEvent.keyDown(document.body, { key: "w" });
    expect(log).toHaveLength(length);
  });

  it("takes both key listeners away with the pad", () => {
    const add = vi.spyOn(window, "addEventListener");
    const remove = vi.spyOn(window, "removeEventListener");
    const { unmount } = draw();
    const mine = add.mock.calls.filter(([name]) => name.startsWith("key"));
    expect(mine.map(([name]) => name).sort()).toEqual(["keydown", "keyup"]);
    act(() => unmount());
    for (const call of mine) expect(remove.mock.calls).toContainEqual(call);
  });

  it("Escape is left to STOP ALL", () => {
    draw();
    expect(key("keyDown", "Escape")).toBe(true);
    expect(log).toEqual([]);
  });
});
