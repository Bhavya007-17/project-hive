// Tests request(): every row of the failure table, the time limit, the abort, and which service a path belongs to.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { example } from "../testing/fixtures.js";
import { RequestError, SERVICES, request, serviceOf } from "./request.js";

const reply = (status, body, { text } = {}) => ({
  status,
  ok: status >= 200 && status < 300,
  text: async () => text ?? (body === undefined ? "" : JSON.stringify(body)),
});

function mockFetch(fn) {
  const spy = vi.fn(fn);
  vi.stubGlobal("fetch", spy);
  return spy;
}

async function caught(promise) {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error("The request did not fail.");
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("serviceOf", () => {
  it("maps paths to services", () => {
    expect(serviceOf("/api/exec/state")).toBe("exec");
    expect(serviceOf("/api/composer/runs?x=1")).toBe("composer");
    expect(serviceOf("/api/gw/rover-01/stop")).toBe("rover-01");
    expect(serviceOf("/api/gw/drone-01/params")).toBe("drone-01");
    expect(serviceOf("/api/fleet/events")).toBe("fleet");
    expect(serviceOf("/api/gw/unknown-99/stop")).toBe("fleet");
    expect(serviceOf("/ws/door2")).toBe("door2");
    expect(serviceOf("/something/else")).toBe("fleet");
  });

  it("has words for every service", () => {
    for (const key of ["exec", "fleet", "composer", "rover-01", "mule-01", "drone-01", "door2"]) {
      expect(SERVICES[key].name).toMatch(/^The /);
      expect(SERVICES[key].still.length).toBeGreaterThan(10);
    }
  });
});

describe("request, success", () => {
  it("sends a plain object as JSON and returns the parsed answer", async () => {
    const spy = mockFetch(async () => reply(200, { ok: 1 }));
    const answer = await request("POST", "/api/exec/missions", { body: { words: "go" } });
    expect(answer).toEqual({ ok: 1 });
    const [path, init] = spy.mock.calls[0];
    expect(path).toBe("/api/exec/missions");
    expect(init.method).toBe("POST");
    expect(init.body).toBe('{"words":"go"}');
    expect(init.headers["content-type"]).toBe("application/json");
  });

  it("sends a Blob as it is", async () => {
    const spy = mockFetch(async () => reply(200, {}));
    const blob = new Blob(["abc"]);
    await request("PUT", "/api/composer/files/x", { body: blob });
    expect(spy.mock.calls[0][1].body).toBe(blob);
    expect(spy.mock.calls[0][1].headers["content-type"]).toBeUndefined();
  });

  it("passes keepalive on", async () => {
    const spy = mockFetch(async () => reply(200, {}));
    await request("POST", "/api/gw/rover-01/stop", { body: {}, keepalive: true });
    expect(spy.mock.calls[0][1].keepalive).toBe(true);
  });

  it("returns nothing for as none, the text for as text, and null for 204", async () => {
    mockFetch(async () => reply(200, undefined, { text: "plain" }));
    expect(await request("GET", "/api/exec/x", { as: "none" })).toBeUndefined();
    expect(await request("GET", "/api/exec/x", { as: "text" })).toBe("plain");
    mockFetch(async () => reply(204));
    expect(await request("DELETE", "/api/exec/x")).toBeNull();
  });
});

describe("request, failures", () => {
  it("no answer is down", async () => {
    mockFetch(async () => {
      throw new TypeError("Failed to fetch");
    });
    const error = await caught(request("GET", "/api/exec/state"));
    expect(error).toBeInstanceOf(RequestError);
    expect(error).toMatchObject({ kind: "down", service: "exec", code: null, words: "The Executive does not answer." });
  });

  it.each([502, 503, 504])("HTTP %i is down", async (status) => {
    mockFetch(async () => reply(status, undefined, { text: "bad gateway" }));
    const error = await caught(request("GET", "/api/composer/runs"));
    expect(error).toMatchObject({ kind: "down", status, service: "composer", words: "The Composer does not answer." });
  });

  it("an exec refusal is refused, with its code and words", async () => {
    const body = example("executive", "exec_refusal--plan-changed");
    mockFetch(async () => reply(409, body));
    const error = await caught(request("POST", "/api/exec/mission/approval", { body: {} }));
    expect(error).toMatchObject({ kind: "refused", status: 409, code: body.refusal, words: body.words, service: "exec" });
    expect(error.body).toEqual(body);
  });

  it("a gateway answer with accepted false is refused, also with status 200", async () => {
    const body = example("gateway", "gateway_answer--refused");
    expect(body.accepted).toBe(false);
    for (const status of [409, 200]) {
      mockFetch(async () => reply(status, body));
      const error = await caught(request("POST", "/api/gw/rover-01/rearm", { body: {} }));
      expect(error.kind).toBe("refused");
      expect(error.code).toBe(body.refused[0].code);
      expect(error.words).toBe(body.refused.map((r) => r.text).join(" "));
      expect(error.service).toBe("rover-01");
    }
  });

  it("a gateway answer that is accepted is returned", async () => {
    const body = example("gateway", "gateway_answer--armed");
    mockFetch(async () => reply(200, body));
    expect(await request("POST", "/api/gw/rover-01/rearm", { body: {} })).toEqual(body);
  });

  it("a Composer refusal is refused, with code and says", async () => {
    const body = example("onboarding", "composer_refusal--stale");
    mockFetch(async () => reply(409, body));
    const error = await caught(request("POST", "/api/composer/runs/c7/review", { body: {} }));
    expect(error).toMatchObject({ kind: "refused", code: body.code, words: body.says, service: "composer" });
  });

  it("any other 4xx or 5xx is failed, with the status in the words", async () => {
    mockFetch(async () => reply(500, { oops: true }));
    const error = await caught(request("GET", "/api/exec/state"));
    expect(error).toMatchObject({ kind: "failed", status: 500, words: "The Executive refused the request (HTTP 500)." });
    mockFetch(async () => reply(404, undefined, { text: "not found" }));
    expect(await caught(request("GET", "/api/gw/mule-01/params"))).toMatchObject({
      kind: "failed",
      status: 404,
      words: "The gateway of mule-01 refused the request (HTTP 404).",
    });
  });

  it("a 2xx that is not JSON is failed when JSON is expected", async () => {
    mockFetch(async () => reply(200, undefined, { text: "<html>" }));
    const error = await caught(request("GET", "/api/fleet"));
    expect(error).toMatchObject({ kind: "failed", words: "The fleet service sent an answer the app cannot read." });
  });

  it("gives up after the time limit", async () => {
    vi.useFakeTimers();
    mockFetch(
      (path, init) =>
        new Promise((resolve, reject) => init.signal.addEventListener("abort", () => reject(new DOMException("x", "AbortError")))),
    );
    const pending = caught(request("GET", "/api/exec/state", { timeoutMs: 1000 }));
    await vi.advanceTimersByTimeAsync(1000);
    expect(await pending).toMatchObject({ kind: "down", words: "The Executive does not answer." });
  });

  it("rejects with kind aborted when the caller aborts", async () => {
    mockFetch(
      (path, init) =>
        new Promise((resolve, reject) => init.signal.addEventListener("abort", () => reject(new DOMException("x", "AbortError")))),
    );
    const controller = new AbortController();
    const pending = caught(request("GET", "/api/exec/state", { signal: controller.signal }));
    controller.abort();
    expect(await pending).toMatchObject({ kind: "aborted" });
  });

  it("rejects at once when the signal was aborted before", async () => {
    const spy = mockFetch(async () => reply(200, {}));
    const controller = new AbortController();
    controller.abort();
    expect(await caught(request("GET", "/api/exec/state", { signal: controller.signal }))).toMatchObject({ kind: "aborted" });
    expect(spy).not.toHaveBeenCalled();
  });

  it("a RequestError has the words as its message", async () => {
    mockFetch(async () => {
      throw new TypeError("x");
    });
    expect((await caught(request("GET", "/api/exec/state"))).message).toBe("The Executive does not answer.");
  });
});
