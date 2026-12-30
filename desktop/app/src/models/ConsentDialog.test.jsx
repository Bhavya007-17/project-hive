// @vitest-environment jsdom
// Tests the question before pictures of the lab go to Google: nobody agrees by accident or without a name.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { getName, setName } from "../api/session.js";
import { ConsentDialog } from "./ConsentDialog.jsx";

const yes = () => screen.getByRole("button", { name: "Allow pictures to Google" });

it("can be allowed only after the people in the lab were told", async () => {
  setName("Sam");
  const onYes = vi.fn();
  render(<ConsentDialog onClose={() => {}} onYes={onYes} />);
  expect(screen.getByRole("dialog", { name: "Send lab pictures to Google?" })).toBeTruthy();
  expect(yes().disabled).toBe(true);
  fireEvent.click(screen.getByRole("checkbox"));
  const before = Date.now() / 1000;
  fireEvent.click(yes());
  await waitFor(() => expect(onYes).toHaveBeenCalledTimes(1));
  const consent = onYes.mock.calls[0][0];
  expect(consent.by).toBe("Sam");
  expect(Math.abs(consent.at - before)).toBeLessThan(5);
});

it("waits for a name before it gives the consent", async () => {
  expect(getName()).toBeNull();
  const onYes = vi.fn();
  render(<ConsentDialog onClose={() => {}} onYes={onYes} />);
  fireEvent.click(screen.getByRole("checkbox"));
  await act(async () => fireEvent.click(yes()));
  expect(onYes).not.toHaveBeenCalled();
  await act(async () => setName("Kim"));
  expect(onYes).toHaveBeenCalledWith(expect.objectContaining({ by: "Kim" }));
});

it("gives nothing on Cancel, and Escape does not close it", () => {
  const onYes = vi.fn();
  const onClose = vi.fn();
  render(<ConsentDialog onClose={onClose} onYes={onYes} />);
  fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
  expect(onClose).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(onClose).toHaveBeenCalledTimes(1);
  expect(onYes).not.toHaveBeenCalled();
});
