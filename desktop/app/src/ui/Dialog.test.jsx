// @vitest-environment jsdom
// Tests the dialog: role, labelled title, focus in and back, Tab kept inside, and no Escape.
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { Dialog } from "./Dialog.jsx";

describe("Dialog", () => {
  it("is a modal dialog named by its title, with actions", () => {
    render(
      <Dialog actions={<button type="button">Confirm</button>} title="Re-arm rover-01">
        <p>Look at the robot first.</p>
      </Dialog>,
    );
    const dialog = screen.getByRole("dialog", { name: "Re-arm rover-01" });
    expect(dialog.getAttribute("aria-modal")).toBe("true");
    expect(screen.getByText("Look at the robot first.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Confirm" })).toBeTruthy();
  });

  it("starts below the header so STOP ALL stays reachable", () => {
    render(<Dialog title="T">x</Dialog>);
    expect(screen.getByRole("dialog").parentElement.className).toContain("top-16");
  });

  it("moves focus into the dialog and gives it back on close", () => {
    function Host() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button onClick={() => setOpen(true)} type="button">
            Open
          </button>
          {open && (
            <Dialog onClose={() => setOpen(false)} title="T">
              <input aria-label="Name" />
            </Dialog>
          )}
        </>
      );
    }
    render(<Host />);
    const opener = screen.getByRole("button", { name: "Open" });
    opener.focus();
    fireEvent.click(opener);
    expect(document.activeElement).toBe(screen.getByRole("dialog"));
    fireEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(opener);
  });

  it("keeps Tab inside, going around from last to first and back", () => {
    render(
      <Dialog title="T">
        <button type="button">One</button>
        <button type="button">Two</button>
      </Dialog>,
    );
    const dialog = screen.getByRole("dialog");
    const close = screen.getAllByRole("button")[0];
    expect(close.getAttribute("aria-label")).toBeNull();
    const two = screen.getByRole("button", { name: "Two" });
    two.focus();
    fireEvent.keyDown(two, { key: "Tab" });
    expect(document.activeElement).toBe(screen.getAllByRole("button")[0]);
    fireEvent.keyDown(document.activeElement, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(two);
    dialog.focus();
    fireEvent.keyDown(dialog, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(two);
  });

  it("has no close button when there is no onClose", () => {
    render(<Dialog title="T">x</Dialog>);
    expect(screen.queryByRole("button", { name: "Close" })).toBeNull();
  });

  it("ignores Escape: Escape is STOP ALL", () => {
    const onClose = vi.fn();
    render(
      <Dialog onClose={onClose} title="T">
        <input aria-label="Name" />
      </Dialog>,
    );
    fireEvent.keyDown(screen.getByLabelText("Name"), { key: "Escape" });
    fireEvent.keyDown(screen.getByRole("dialog"), { key: "Escape" });
    expect(onClose).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeTruthy();
  });

  it("does not close when the backdrop is clicked", () => {
    const onClose = vi.fn();
    render(
      <Dialog onClose={onClose} title="T">
        x
      </Dialog>,
    );
    fireEvent.mouseDown(screen.getByRole("dialog").parentElement);
    fireEvent.click(screen.getByRole("dialog").parentElement);
    expect(onClose).not.toHaveBeenCalled();
  });
});
