// @vitest-environment jsdom
// The question of the browser before the last window closes during a mission.
import { act, renderHook } from "@testing-library/react";
import { expect, test } from "vitest";
import { setSlices } from "../api/store.js";
import { missionStateAt } from "../testing/fixtures.js";
import { useLeaveWarning } from "./useLeaveWarning.js";

const asksBeforeLeaving = () => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));

test("asks only in the last window, and only while a mission is not over", () => {
  const { unmount } = renderHook(() => useLeaveWarning());
  expect(asksBeforeLeaving()).toBe(false);
  act(() => setSlices({ mission: missionStateAt(1) }));
  expect(asksBeforeLeaving()).toBe(false);
  act(() => setSlices({ mission: missionStateAt(33) }));
  expect(asksBeforeLeaving()).toBe(true);
  act(() => setSlices({ windows: 2 }));
  expect(asksBeforeLeaving()).toBe(false);
  act(() => setSlices({ windows: 1 }));
  expect(asksBeforeLeaving()).toBe(true);
  act(() => setSlices({ mission: missionStateAt(333) }));
  expect(asksBeforeLeaving()).toBe(false);
  act(() => setSlices({ mission: missionStateAt(33) }));
  unmount();
  expect(asksBeforeLeaving()).toBe(false);
});
