// @vitest-environment jsdom
// Tests the service clock: the offset from the first fleet status, and a hook that redraws on its own tick.
import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { noteServerTime, serverNow, useNow } from "./time.js";

afterEach(() => {
  noteServerTime(Date.now() / 1000);
});

describe("serverNow", () => {
  it("follows the clock of the service, not of the browser", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-12-25T12:00:00Z"));
    const browser = Date.now() / 1000;
    noteServerTime(1798113600);
    expect(serverNow()).toBeCloseTo(1798113600, 3);
    vi.advanceTimersByTime(5000);
    expect(serverNow()).toBeCloseTo(1798113605, 3);
    expect(serverNow()).not.toBeCloseTo(browser + 5, 0);
  });

  it("ignores a time that is not a number", () => {
    vi.useFakeTimers();
    vi.setSystemTime(1_000_000);
    noteServerTime(1000);
    noteServerTime(undefined);
    noteServerTime(Number.NaN);
    expect(serverNow()).toBeCloseTo(1000, 3);
  });
});

describe("useNow", () => {
  it("draws again every interval and stops when unmounted", () => {
    vi.useFakeTimers();
    vi.setSystemTime(1_000_000);
    noteServerTime(1000);
    const { result, unmount } = renderHook(() => useNow(500));
    expect(result.current).toBeCloseTo(1000, 3);
    act(() => vi.advanceTimersByTime(500));
    expect(result.current).toBeCloseTo(1000.5, 3);
    act(() => vi.advanceTimersByTime(1000));
    expect(result.current).toBeCloseTo(1001.5, 3);
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });

  it("draws at once when the first message shows another clock", () => {
    vi.useFakeTimers();
    vi.setSystemTime(1_000_000);
    noteServerTime(1000);
    const { result } = renderHook(() => useNow());
    act(() => noteServerTime(500));
    expect(result.current).toBeCloseTo(500, 3);
  });

  it("ticks once a second by default", () => {
    vi.useFakeTimers();
    const { result } = renderHook(() => useNow());
    const start = result.current;
    act(() => vi.advanceTimersByTime(1000));
    expect(result.current - start).toBeCloseTo(1, 3);
  });
});
