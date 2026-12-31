// Tests the requests of the Models page: addresses with and without a robot, the saved page, and the long time limit.
import fs from "node:fs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { example } from "../testing/fixtures.js";
import { clearSlot, listSlots, saveSlot, TEST_MS, testSlot } from "./models.js";
import { setName } from "./session.js";

let calls;
let reply;

beforeEach(() => {
  calls = [];
  reply = { status: 200, text: "[]" };
  vi.stubGlobal("fetch", (path, init) => {
    calls.push({ path, method: init.method, body: init.body && JSON.parse(init.body) });
    if (reply) return Promise.resolve({ status: reply.status, ok: reply.status < 300, text: async () => reply.text });
    return new Promise((resolve, reject) => {
      init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
    });
  });
  setName("Sam");
});

afterEach(() => vi.unstubAllGlobals());

it("listSlots reads all jobs", async () => {
  const slots = [example("executive", "model_slot--decide")];
  reply.text = JSON.stringify(slots);
  await expect(listSlots()).resolves.toEqual(slots);
  expect(calls).toMatchObject([{ method: "GET", path: "/api/exec/llm/slots" }]);
});

describe("saveSlot", () => {
  it("sends the choice for every robot, with the name and without what only the answer carries", async () => {
    const slot = {
      ...example("executive", "model_slot--decide"),
      chosen_by: "Kim",
      key_present: true,
      last_check: example("executive", "model_check--name-is-gone"),
    };
    await saveSlot(slot);
    expect(calls).toMatchObject([{ method: "PUT", path: "/api/exec/llm/slots/decide" }]);
    expect(calls[0].body).toMatchObject({ job: "decide", model_id: slot.model_id, endpoint: slot.endpoint, chosen_by: "Sam" });
    expect(calls[0].body).not.toHaveProperty("key_present");
    expect(calls[0].body).not.toHaveProperty("last_check");
    checkPage(calls[0].body);
  });

  it("sends the choice for one robot in the page, not in the address", async () => {
    await saveSlot(example("executive", "model_slot--drone-thinks-less"));
    expect(calls[0].path).toBe("/api/exec/llm/slots/decide");
    expect(calls[0].body.robot_id).toBe("drone-01");
    checkPage(calls[0].body);
  });

  it("waits longer than two rounds of the code checker", () => {
    const python = fs.readFileSync(new URL("../../../common/hive_common/models.py", import.meta.url), "utf8");
    const checkerMs = 1000 * Number(/^CHECKER_QUIET_S = ([\d.]+)/m.exec(python)[1]);
    expect(TEST_MS).toBeGreaterThan(2 * checkerMs);
  });

  it("waits 30 minutes for the test steps", async () => {
    vi.useFakeTimers();
    reply = null;
    const failed = vi.fn();
    saveSlot(example("executive", "model_slot--decide")).catch(failed);
    await vi.advanceTimersByTimeAsync(29.9 * 60 * 1000);
    expect(calls).toHaveLength(1);
    expect(failed).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(10 * 1000);
    expect(failed.mock.calls[0][0]).toMatchObject({ kind: "down", service: "exec" });
  });
});

it("testSlot names the robot only when there is one", async () => {
  reply.text = JSON.stringify(example("executive", "model_check--name-is-gone"));
  await expect(testSlot("decide")).resolves.toEqual(example("executive", "model_check--name-is-gone"));
  await testSlot("decide", "drone-01");
  expect(calls.map((c) => `${c.method} ${c.path}`)).toEqual([
    "POST /api/exec/llm/slots/decide/test",
    "POST /api/exec/llm/slots/decide/test?robot_id=drone-01",
  ]);
});

it("clearSlot takes the empty answer", async () => {
  reply = { status: 204, text: "" };
  await expect(clearSlot("decide", "drone-01")).resolves.toBeUndefined();
  expect(calls).toMatchObject([{ method: "DELETE", path: "/api/exec/llm/slots/decide?robot_id=drone-01" }]);
});
