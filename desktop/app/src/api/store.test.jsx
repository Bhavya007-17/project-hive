// @vitest-environment jsdom
// Tests the store: slices, change notices, reset, and that a component redraws only for its own slice.
import { act, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { getStore, resetStore, setSlices, subscribe, useSlice } from "./store.js";

describe("store", () => {
  it("starts with every slice", () => {
    const s = getStore();
    expect(s.conn).toEqual({
      exec: { up: null, since: null },
      fleet: { up: null, since: null },
      composer: { up: null, since: null },
      door2: { up: null, since: null },
    });
    expect([s.mission, s.fleet, s.robots, s.runs]).toEqual([null, null, null, null]);
    expect([s.log, s.plans, s.results, s.windows, s.leader]).toEqual([[], [], {}, 1, true]);
    expect(s.world).toEqual({ objects: {}, robots: {}, sightings: {}, zones: {}, session: null });
  });

  it("setSlices changes only the named slices and tells the listeners", () => {
    const seen = vi.fn();
    const stop = subscribe(seen);
    const before = getStore();
    setSlices({ windows: 3 });
    expect(getStore().windows).toBe(3);
    expect(getStore().leader).toBe(true);
    expect(getStore()).not.toBe(before);
    expect(seen).toHaveBeenCalledTimes(1);
    expect(seen.mock.calls[0][0].windows).toBe(3);
    stop();
    setSlices({ windows: 4 });
    expect(seen).toHaveBeenCalledTimes(1);
  });

  it("stays quiet when nothing changed", () => {
    const seen = vi.fn();
    subscribe(seen);
    const mission = { schema: "hive.mission_state/v1" };
    setSlices({ mission });
    setSlices({ mission });
    expect(seen).toHaveBeenCalledTimes(1);
  });

  it("refuses a slice that does not exist", () => {
    expect(() => setSlices({ nothing: 1 })).toThrow(/no slice "nothing"/);
  });

  it("resetStore brings back fresh start values", () => {
    setSlices({ log: [{ seq: 1 }], windows: 5 });
    resetStore();
    expect(getStore().log).toEqual([]);
    expect(getStore().windows).toBe(1);
  });

  it("does not share start values between resets", () => {
    const first = getStore().results;
    resetStore();
    expect(getStore().results).not.toBe(first);
  });
});

describe("useSlice", () => {
  function Windows({ onRender }) {
    onRender();
    return <p>windows: {useSlice("windows")}</p>;
  }
  function Leader() {
    return <p>leader: {String(useSlice("leader"))}</p>;
  }

  it("draws the slice and draws again when it changes", () => {
    render(<Windows onRender={() => {}} />);
    expect(screen.getByText("windows: 1")).toBeTruthy();
    act(() => setSlices({ windows: 2 }));
    expect(screen.getByText("windows: 2")).toBeTruthy();
  });

  it("does not draw again for another slice", () => {
    const onRender = vi.fn();
    render(
      <>
        <Windows onRender={onRender} />
        <Leader />
      </>,
    );
    const count = onRender.mock.calls.length;
    act(() => setSlices({ leader: false }));
    expect(screen.getByText("leader: false")).toBeTruthy();
    expect(onRender.mock.calls.length).toBe(count);
  });

  it("stops listening when the component goes", () => {
    const { unmount } = render(<Leader />);
    unmount();
    expect(() => act(() => setSlices({ leader: false }))).not.toThrow();
  });

  it("throws for a slice that does not exist", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    function Bad() {
      return useSlice("nothing");
    }
    expect(() => render(<Bad />)).toThrow(/no slice/);
    vi.restoreAllMocks();
  });
});
