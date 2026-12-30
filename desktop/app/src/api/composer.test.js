// Tests the requests to the Composer: path, body against the shared page, files, and the reload after a decision.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { example } from "../testing/fixtures.js";
import { startClient } from "./client.js";
import * as composer from "./composer.js";
import { setName } from "./session.js";

const run = example("onboarding", "onboarding_run--waits-for-person");
const bundle = example("onboarding", "review_bundle--rover");

let calls;
let reply;
let port;
let client;

beforeEach(() => {
  calls = [];
  reply = { status: 200, body: run };
  vi.stubGlobal("window", new EventTarget());
  vi.stubGlobal("fetch", async (path, init) => {
    const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    calls.push({ path, method: init.method, body, signal: init.signal });
    const text = reply.body === undefined ? "" : JSON.stringify(reply.body);
    return { status: reply.status, ok: reply.status < 300, text: async () => text };
  });
  port = { sent: [], postMessage: (message) => port.sent.push(message) };
  client = startClient(port);
  setName("Maya");
});

afterEach(() => {
  client.close();
  vi.unstubAllGlobals();
});

describe("reading", () => {
  const cases = [
    ["getGaps", () => composer.getGaps("rover-01"), "/api/composer/robots/rover-01/gaps"],
    ["getDrift", () => composer.getDrift("rover-01"), "/api/composer/robots/rover-01/drift"],
    ["getFile", () => composer.getFile("rover-01", 2, "package.json"), "/api/composer/robots/rover-01/versions/2/package.json"],
    ["getBundle", () => composer.getBundle("c7"), "/api/composer/runs/c7/bundle"],
    ["getTestPlan", () => composer.getTestPlan("c7"), "/api/composer/runs/c7/plan"],
    ["listApprovals", () => composer.listApprovals(), "/api/composer/approvals"],
  ];

  it.each(cases)("%s asks its path", async (_name, ask, path) => {
    reply.body = { some: "page" };
    await expect(ask()).resolves.toEqual({ some: "page" });
    expect(calls).toMatchObject([{ method: "GET", path }]);
    expect(port.sent.some((message) => message.type === "reload")).toBe(false);
  });

  it("takes 404 for a drift report or a file as none", async () => {
    reply = { status: 404, body: undefined };
    await expect(composer.getDrift("rover-01")).resolves.toBeNull();
    await expect(composer.getFile("rover-01", 1, "calibration.json")).resolves.toBeNull();
    await expect(composer.getGaps("rover-01")).rejects.toMatchObject({ status: 404 });
  });

  it("passes every other failure on", async () => {
    reply = { status: 503, body: undefined };
    await expect(composer.getDrift("rover-01")).rejects.toMatchObject({ kind: "down", service: "composer" });
  });

  it("asks for no other file", async () => {
    await expect(composer.getFile("rover-01", 1, "../secrets")).rejects.toThrow('no file "../secrets"');
    expect(calls).toHaveLength(0);
  });

  it("stops when the caller stops", async () => {
    const controller = new AbortController();
    controller.abort();
    vi.stubGlobal("fetch", async (_path, { signal }) => signal.throwIfAborted());
    await expect(composer.getBundle("c7", { signal: controller.signal })).rejects.toMatchObject({ kind: "aborted" });
  });
});

describe("putFile", () => {
  it("sends the bytes to the address of their hash", async () => {
    reply = { status: 204, body: undefined };
    const file = new File(["abc"], "base.yaml");
    // The one-block example of FIPS 180-2, appendix B.1.
    const hash = "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
    await expect(composer.putFile(file)).resolves.toBe(hash);
    expect(calls[0]).toMatchObject({ method: "PUT", path: `/api/composer/files/${encodeURIComponent(hash)}` });
    expect(calls[0].body).toBe(file);
  });

  it("says why it cannot work on a page without a secure address", async () => {
    vi.stubGlobal("crypto", {});
    await expect(composer.putFile(new File(["abc"], "a"))).rejects.toThrow(/Hive desktop/);
    expect(calls).toHaveLength(0);
  });
});

describe("deciding", () => {
  const without = (page, ...names) => Object.fromEntries(Object.entries(page).filter(([name]) => !names.includes(name)));
  const answers = example("onboarding", "review_decision--answers");
  const versions = example("onboarding", "final_decision--test-again").versions;
  const hashes = { bundle_hash: bundle.bundle_hash, plan_hash: bundle.plan_hash };

  const cases = [
    ["startRun", () => composer.startRun(without(example("onboarding", "intake--rover"), "schema", "by")), "", example("onboarding", "intake--rover")],
    [
      "sendRunCommand with a setup",
      () => composer.sendRunCommand("c7", "pick_setup", { setupId: "with_arm" }),
      "/c7/commands",
      example("onboarding", "run_command--pick"),
    ],
    [
      "sendRunCommand",
      () => composer.sendRunCommand("c7", "read_again"),
      "/c7/commands",
      { schema: "hive.run_command/v1", command: "read_again", by: "Maya" },
    ],
    [
      "sendReview with answers",
      () => composer.sendReview("c7", { bundle, verdict: "change", answers: answers.answers, margins: answers.margins }),
      "/c7/review",
      answers,
    ],
    [
      "sendReview that approves",
      () => composer.sendReview("c7", { bundle, verdict: "approve", answers: [], margins: [], says: "" }),
      "/c7/review",
      { schema: "hive.review_decision/v1", ...hashes, verdict: "approve", by: "Maya" },
    ],
    [
      "sendReview that rejects",
      () => composer.sendReview("c7", { bundle, verdict: "reject", says: "Wrong robot" }),
      "/c7/review",
      { schema: "hive.review_decision/v1", ...hashes, verdict: "reject", says: "Wrong robot", by: "Maya" },
    ],
    [
      "sendTestCommand start",
      () => composer.sendTestCommand("c7", "base.motion", { command: "start", watcher: "Leo" }),
      "/c7/tests/base.motion",
      example("onboarding", "test_command--start"),
    ],
    [
      "sendTestCommand done",
      () => composer.sendTestCommand("c7", "base.motion", { command: "done", step: 1 }),
      "/c7/tests/base.motion",
      example("onboarding", "test_command--done"),
    ],
    [
      "sendFinal test again",
      () => composer.sendFinal("c7", { versions, verdict: "test_again", tests: ["pick_box"], says: "The box stood crooked." }),
      "/c7/approval",
      example("onboarding", "final_decision--test-again"),
    ],
    [
      "sendFinal approve",
      () => composer.sendFinal("c7", { versions, verdict: "approve", tests: [] }),
      "/c7/approval",
      { schema: "hive.final_decision/v1", versions, verdict: "approve", by: "Maya" },
    ],
  ];

  it.each(cases)("%s sends its page and asks for the lists again", async (_name, send, path, body) => {
    await expect(send()).resolves.toEqual(run);
    expect(calls).toMatchObject([{ method: "POST", path: `/api/composer/runs${path}` }]);
    expect(calls[0].body).toEqual(body);
    checkPage(calls[0].body);
    expect(port.sent.at(-1)).toEqual({ type: "reload", what: "composer" });
  });

  it("does not ask for the lists after a refusal", async () => {
    reply = { status: 409, body: example("onboarding", "composer_refusal--stale") };
    await expect(composer.sendReview("c7", { bundle, verdict: "approve" })).rejects.toMatchObject({ kind: "refused", status: 409 });
    expect(port.sent.at(-1).type).toBe("hello");
  });
});
