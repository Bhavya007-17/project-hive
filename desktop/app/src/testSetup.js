// Cleans up after every test so that no timer, mounted screen, toast or stored name outlives its test.
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { resetStore } from "./api/store.js";
import { clearToasts } from "./ui/Toasts.jsx";

/* jsdom has no PointerEvent. A browser's one is a mouse event with these fields. */
if (typeof window !== "undefined" && !window.PointerEvent) {
  window.PointerEvent = class extends MouseEvent {
    constructor(type, { pointerId = 0, pointerType = "", isPrimary = false, ...init } = {}) {
      super(type, init);
      Object.assign(this, { pointerId, pointerType, isPrimary });
    }
  };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  resetStore();
  clearToasts();
  if (typeof sessionStorage !== "undefined") sessionStorage.clear();
});
