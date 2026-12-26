// @vitest-environment jsdom
// Tests useAction (busy, kept refusal, no double run) and useRequest (load, reload, newer call cancels the older).
import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RequestError } from "./request.js";
import { useAction } from "./useAction.js";
import { useRequest } from "./useRequest.js";

const deferred = () => {
  let resolve, reject;
  const promise = new Promise((res, rej) => ({ resolve, reject } = { resolve: res, reject: rej }));
  return { promise, resolve, reject };
};
const settle = () =>
  act(async () => {
    for (let i = 0; i < 6; i += 1) await Promise.resolve();
  });
const refusal = () => new RequestError({ kind: "refused", service: "exec", code: "plan_changed", words: "The plan changed." });

describe("useAction", () => {
  it("is busy while the action runs and returns its result", async () => {
    const gate = deferred();
    const { result } = renderHook(() => useAction());
    let outcome;
    act(() => {
      outcome = result.current.run(() => gate.promise);
    });
    expect(result.current.busy).toBe(true);
    await act(async () => {
      gate.resolve("done");
      await outcome;
    });
    expect(await outcome).toBe("done");
    expect(result.current.busy).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("keeps the refusal and returns undefined", async () => {
    const { result } = renderHook(() => useAction());
    let value = "unset";
    await act(async () => {
      value = await result.current.run(async () => {
        throw refusal();
      });
    });
    expect(value).toBeUndefined();
    expect(result.current.error.code).toBe("plan_changed");
    expect(result.current.busy).toBe(false);
    act(() => result.current.clear());
    expect(result.current.error).toBeNull();
  });

  it("clears the old refusal when it runs again", async () => {
    const { result } = renderHook(() => useAction());
    await act(async () => {
      await result.current.run(async () => {
        throw refusal();
      });
    });
    await act(async () => {
      await result.current.run(async () => 1);
    });
    expect(result.current.error).toBeNull();
  });

  it("does nothing for a second run while busy", async () => {
    const gate = deferred();
    const { result } = renderHook(() => useAction());
    let calls = 0;
    let first;
    act(() => {
      first = result.current.run(() => {
        calls += 1;
        return gate.promise;
      });
    });
    let second = "unset";
    await act(async () => {
      second = await result.current.run(async () => {
        calls += 1;
        return "second";
      });
    });
    expect(second).toBeUndefined();
    expect(calls).toBe(1);
    await act(async () => {
      gate.resolve("first");
      await first;
    });
    expect(await first).toBe("first");
  });

  it("does not set state after unmount", async () => {
    const gate = deferred();
    const { result, unmount } = renderHook(() => useAction());
    let pending;
    act(() => {
      pending = result.current.run(() => gate.promise);
    });
    unmount();
    gate.reject(refusal());
    await expect(pending).resolves.toBeUndefined();
  });
});

describe("useRequest", () => {
  it("loads and gives the data", async () => {
    const { result } = renderHook(() => useRequest(async () => ({ n: 1 }), []));
    expect(result.current.loading).toBe(true);
    await settle();
    expect(result.current.data).toEqual({ n: 1 });
    expect(result.current.error).toBeNull();
  });

  it("keeps the error", async () => {
    const { result } = renderHook(() =>
      useRequest(async () => {
        throw refusal();
      }, []),
    );
    await settle();
    expect(result.current.error.code).toBe("plan_changed");
  });

  it("loads again when the inputs change and aborts the older call", async () => {
    const signals = [];
    const { result, rerender } = renderHook(
      ({ id }) =>
        useRequest(async ({ signal }) => {
          signals.push(signal);
          return id;
        }, [id]),
      { initialProps: { id: "a" } },
    );
    await settle();
    expect(result.current.data).toBe("a");
    rerender({ id: "b" });
    await settle();
    expect(result.current.data).toBe("b");
    expect(signals[0].aborted).toBe(true);
    expect(signals[1].aborted).toBe(false);
  });

  it("drops the answer of an older call that comes late", async () => {
    const gates = { a: deferred(), b: deferred() };
    const { result, rerender } = renderHook(({ id }) => useRequest(() => gates[id].promise, [id]), { initialProps: { id: "a" } });
    rerender({ id: "b" });
    await act(async () => {
      gates.b.resolve("b-data");
      await gates.b.promise;
    });
    await act(async () => {
      gates.a.resolve("a-data");
      await gates.a.promise;
    });
    await settle();
    expect(result.current.data).toBe("b-data");
  });

  it("reload loads again", async () => {
    let n = 0;
    const { result } = renderHook(() => useRequest(async () => (n += 1), []));
    await settle();
    expect(result.current.data).toBe(1);
    act(() => result.current.reload());
    await settle();
    expect(result.current.data).toBe(2);
  });

  it("aborts on unmount", async () => {
    let seen;
    const { unmount } = renderHook(() =>
      useRequest(({ signal }) => {
        seen = signal;
        return new Promise(() => {});
      }, []),
    );
    await settle();
    expect(seen).toBeDefined();
    unmount();
    expect(seen.aborted).toBe(true);
  });
});
