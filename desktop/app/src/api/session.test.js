// @vitest-environment jsdom
// Tests the operator's name: kept per session, trimmed, 1 to 60 characters, asked for when a request needs it.
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { getName, requireName, setName, useName, useNameAsked } from "./session.js";

describe("name", () => {
  it("has no name at first", () => {
    expect(getName()).toBeNull();
  });

  it("keeps a trimmed name in the session", () => {
    setName("  Sam  ");
    expect(getName()).toBe("Sam");
    expect(sessionStorage.getItem("hive:name")).toBe("Sam");
  });

  it("refuses an empty name and a name of more than 60 characters", () => {
    expect(() => setName("   ")).toThrow(RangeError);
    expect(() => setName("x".repeat(61))).toThrow(RangeError);
    expect(() => setName("x".repeat(60))).not.toThrow();
  });
});

describe("requireName", () => {
  it("answers at once when there is a name", async () => {
    setName("Sam");
    await expect(requireName()).resolves.toBe("Sam");
  });

  it("waits until a name is set, then answers every waiting call", async () => {
    const first = requireName();
    const second = requireName();
    let done = 0;
    first.then(() => (done += 1));
    second.then(() => (done += 1));
    await Promise.resolve();
    expect(done).toBe(0);
    setName("Ana");
    await expect(Promise.all([first, second])).resolves.toEqual(["Ana", "Ana"]);
  });
});

describe("hooks", () => {
  it("useName follows the name", () => {
    const { result } = renderHook(() => useName());
    expect(result.current).toBeNull();
    act(() => setName("Sam"));
    expect(result.current).toBe("Sam");
  });

  it("useNameAsked is true at the first opening, and false once there is a name", () => {
    const { result } = renderHook(() => useNameAsked());
    expect(result.current).toBe(true);
    act(() => setName("Sam"));
    expect(result.current).toBe(false);
  });

  it("useNameAsked is false when the name is known, even when someone requires it", async () => {
    setName("Sam");
    const { result } = renderHook(() => useNameAsked());
    await act(async () => {
      await requireName();
    });
    expect(result.current).toBe(false);
  });
});
