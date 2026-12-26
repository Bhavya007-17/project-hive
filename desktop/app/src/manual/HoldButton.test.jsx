// @vitest-environment jsdom
// Tests that the held button starts once and that each way of letting go calls onRelease exactly once.
import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { HoldButton } from "./HoldButton.jsx";

let log;
const props = (more = {}) => ({
  label: "Forward",
  enabled: true,
  active: false,
  onPress: () => log.push("press"),
  onRelease: () => log.push("release"),
  ...more,
});
const button = () => screen.getByRole("button", { name: "Forward" });
const down = (more = {}) => fireEvent.pointerDown(button(), { button: 0, buttons: 1, pointerId: 1, isPrimary: true, ...more });

beforeEach(() => {
  log = [];
});

describe("letting go", () => {
  it.each([
    ["pointer up", () => fireEvent.pointerUp(button(), { pointerId: 1 })],
    ["pointer cancel", () => fireEvent.pointerCancel(button(), { pointerId: 1 })],
    ["lost pointer capture", () => fireEvent.lostPointerCapture(button(), { pointerId: 1 })],
    ["the button loses the focus", () => fireEvent.blur(button())],
    ["Space", () => fireEvent.keyDown(button(), { key: " " })],
    ["a second pointer on the button", () => down({ pointerId: 2 })],
    [
      "the main mouse button comes up while another one stays down",
      () => fireEvent.pointerMove(button(), { button: 0, buttons: 2, pointerId: 1 }),
    ],
  ])("%s", (_, letGo) => {
    render(<HoldButton {...props()} />);
    down();
    expect(log).toEqual(["press"]);
    letGo();
    expect(log).toEqual(["press", "release"]);
    fireEvent.pointerUp(button(), { pointerId: 1 });
    fireEvent.lostPointerCapture(button(), { pointerId: 1 });
    expect(log).toEqual(["press", "release"]);
  });

  it("the button becomes grey while it is held", () => {
    const { rerender } = render(<HoldButton {...props()} />);
    down();
    rerender(<HoldButton {...props({ enabled: false, reason: "Stopped." })} />);
    expect(log).toEqual(["press", "release"]);
  });

  it("the button goes away while it is held", () => {
    const { unmount } = render(<HoldButton {...props()} />);
    down();
    unmount();
    expect(log).toEqual(["press", "release"]);
  });

  it("calls the latest onRelease, not the one from the time of the press", () => {
    const { rerender } = render(<HoldButton {...props()} />);
    down();
    rerender(<HoldButton {...props({ onRelease: () => log.push("latest") })} />);
    fireEvent.pointerUp(button(), { pointerId: 1 });
    expect(log).toEqual(["press", "latest"]);
  });

  it("a move with the button still down keeps the hold", () => {
    render(<HoldButton {...props()} />);
    down();
    fireEvent.pointerMove(button(), { buttons: 1, pointerId: 1 });
    expect(log).toEqual(["press"]);
  });
});

describe("starting", () => {
  it.each([
    ["the right mouse button", { button: 2, buttons: 2 }],
    ["a second finger", { pointerType: "touch", isPrimary: false, pointerId: 5 }],
  ])("%s starts nothing", (_, more) => {
    render(<HoldButton {...props()} />);
    down(more);
    fireEvent.pointerUp(button(), { pointerId: 1 });
    expect(log).toEqual([]);
  });

  it("a click alone, a hover and an up without a press do nothing", () => {
    render(<HoldButton {...props()} />);
    fireEvent.click(button());
    fireEvent.pointerMove(button(), { buttons: 0, pointerId: 1 });
    fireEvent.pointerUp(button(), { pointerId: 1 });
    expect(log).toEqual([]);
  });

  it("catches the pointer, so that letting go beside the button is heard", () => {
    render(<HoldButton {...props()} />);
    button().setPointerCapture = vi.fn();
    down({ pointerId: 9 });
    expect(button().setPointerCapture).toHaveBeenCalledWith(9);
    expect(log).toEqual(["press"]);
  });

  it("starts nothing when the pointer cannot be caught", () => {
    render(<HoldButton {...props()} />);
    button().setPointerCapture = () => {
      throw new DOMException("No active pointer", "NotFoundError");
    };
    down();
    expect(log).toEqual([]);
  });

  it("a grey button starts nothing and says why", () => {
    render(<HoldButton {...props({ enabled: false, reason: "Stopped. Re-arm it first.", title: "0.1 m/s" })} />);
    expect(button().disabled).toBe(true);
    expect(button().title).toBe("Stopped. Re-arm it first.");
    down();
    fireEvent.keyDown(button(), { key: "Enter" });
    expect(log).toEqual([]);
  });
});

describe("Enter on the focused button", () => {
  const enter = (more = {}) => fireEvent.keyDown(button(), { key: "Enter", ...more });

  it("holds until the key comes up, and repeats start nothing", () => {
    render(<HoldButton {...props()} />);
    enter();
    enter({ repeat: true });
    enter({ repeat: true });
    expect(log).toEqual(["press"]);
    fireEvent.keyUp(button(), { key: "Enter" });
    expect(log).toEqual(["press", "release"]);
  });

  it("a key that was down before the button got the focus starts nothing", () => {
    render(<HoldButton {...props()} />);
    enter({ repeat: true });
    enter({ ctrlKey: true });
    expect(log).toEqual([]);
  });

  it("the lost focus and any other key end it", () => {
    render(<HoldButton {...props()} />);
    enter();
    fireEvent.blur(button());
    enter();
    fireEvent.keyDown(button(), { key: "Alt" });
    expect(log).toEqual(["press", "release", "press", "release"]);
  });

  it("while a pointer holds the button it ends that hold and starts no second one", () => {
    render(<HoldButton {...props()} />);
    down();
    enter();
    expect(log).toEqual(["press", "release"]);
    fireEvent.keyUp(button(), { key: "Enter" });
    fireEvent.pointerUp(button(), { pointerId: 1 });
    expect(log).toEqual(["press", "release"]);
  });

  it("does not click the button as well", () => {
    render(<HoldButton {...props()} />);
    expect(enter()).toBe(false);
    expect(enter({ repeat: true })).toBe(false);
  });

  it("Escape is left to STOP ALL", () => {
    render(<HoldButton {...props()} />);
    expect(fireEvent.keyDown(button(), { key: "Escape" })).toBe(true);
    expect(log).toEqual([]);
  });
});

it("opens no menu on a long press, and says whether it is held", () => {
  const { rerender } = render(<HoldButton {...props()} />);
  expect(fireEvent.contextMenu(button())).toBe(false);
  expect(button().getAttribute("aria-pressed")).toBe("false");
  rerender(<HoldButton {...props({ active: true })} />);
  expect(button().getAttribute("aria-pressed")).toBe("true");
});
