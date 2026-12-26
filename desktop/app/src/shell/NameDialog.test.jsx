// @vitest-environment jsdom
// The name of the operator: asked at the start and when an action waits for it, and changed on a click.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { getName, requireName, setName } from "../api/session.js";
import { NameDialog } from "./NameDialog.jsx";

afterEach(() => vi.unstubAllGlobals());

const field = () => screen.getByLabelText("Your name");
const goOn = () => screen.getByRole("button", { name: "Go on" });

test("a fresh window asks for the name, and cannot be waved away", () => {
  render(<NameDialog />);
  expect(document.activeElement).toBe(field());
  expect(field().maxLength).toBe(60);
  expect(screen.getByText("Your name goes on approvals, re-arms and hand-backs. It is a label, not a login.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Close" })).toBeNull();
  expect(goOn().disabled).toBe(true);
  fireEvent.change(field(), { target: { value: "   " } });
  expect(goOn().disabled).toBe(true);
  fireEvent.change(field(), { target: { value: "  Sam " } });
  fireEvent.click(goOn());
  expect(getName()).toBe("Sam");
  expect(screen.queryByRole("dialog")).toBeNull();
});

test("an action that waits for the name goes on with it", async () => {
  render(<NameDialog />);
  const waits = requireName();
  fireEvent.change(field(), { target: { value: "Sam" } });
  fireEvent.submit(field());
  await expect(waits).resolves.toBe("Sam");
});

test("the name can be changed, or kept with Close", () => {
  setName("Sam");
  const onClose = vi.fn();
  const { rerender } = render(<NameDialog onClose={onClose} />);
  expect(screen.queryByRole("dialog")).toBeNull();
  rerender(<NameDialog onClose={onClose} open />);
  expect(field().value).toBe("Sam");
  fireEvent.click(screen.getByRole("button", { name: "Close" }));
  expect(onClose).toHaveBeenCalledTimes(1);
  expect(getName()).toBe("Sam");
  fireEvent.change(field(), { target: { value: "Ana" } });
  fireEvent.click(goOn());
  expect(getName()).toBe("Ana");
  expect(onClose).toHaveBeenCalledTimes(2);
});

test("the browser is asked for notifications only after a click", async () => {
  const requestPermission = vi.fn(async () => "granted");
  vi.stubGlobal("Notification", { permission: "default", requestPermission });
  render(<NameDialog />);
  expect(requestPermission).not.toHaveBeenCalled();
  await act(async () => fireEvent.click(screen.getByRole("button", { name: "Allow notifications" })));
  expect(requestPermission).toHaveBeenCalledTimes(1);
  expect(screen.getByText("Notifications are on.")).toBeTruthy();
});

test("without notifications in the browser there is no button that does nothing", () => {
  vi.stubGlobal("Notification", { permission: "denied" });
  render(<NameDialog />);
  expect(screen.queryByRole("button", { name: "Allow notifications" })).toBeNull();
  expect(screen.getByText(/Notifications are off in this browser/)).toBeTruthy();
});
