// @vitest-environment jsdom
// The whole play server over real requests, its command line, and the test start of the app with a stand-in for the screens.
import { execFile } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { waitFor } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getStore, useSlice } from "../src/api/store.js";
import { example } from "../src/testing/fixtures.js";
import { useWorld } from "../src/api/world.js";
import { MODEL_FAULTS } from "./models.mjs";
import { checkPage } from "./pages.mjs";
import { createPlay } from "./play.mjs";
import { CONTRACTS, GRAY_JPEG, listCases, loadScript } from "./script.mjs";
import { createEventSource } from "./testing/eventSource.mjs";

vi.mock("../src/App.jsx", () => ({
  default: function StandIn() {
    const { objects } = useWorld();
    const [state, robots] = [useSlice("mission")?.state, useSlice("fleet")?.robots.length];
    return createElement("p", null, `mission ${state ?? "none"}, ${robots ?? 0} robots, objects ${Object.keys(objects).join()}`);
  },
}));
const { startApp } = await import("./testing/startApp.jsx");

const DEV = path.resolve(CONTRACTS, "../desktop/app/dev");
const closers = [];
afterEach(async () => {
  while (closers.length) await closers.pop()();
});

async function open(options) {
  const play = await createPlay({ speed: 0, ...options });
  closers.push(play.close);
  return play;
}

async function ask(play, address, { method = "GET", body, headers = {} } = {}) {
  const sent = body === undefined ? {} : { body: typeof body === "string" ? body : JSON.stringify(body) };
  const response = await fetch(play.url + address, { method, headers: { "content-type": "application/json", ...headers }, ...sent });
  const text = await response.text();
  const isJson = response.headers.get("content-type")?.includes("json") && !address.endsWith("export");
  return { status: response.status, type: response.headers.get("content-type"), body: isJson ? JSON.parse(text) : text };
}
const post = (play, address, body) => ask(play, address, { method: "POST", body });
const act = { schema: "hive.operator_act/v1", act_id: "act-1", operator_name: "Sam" };
const stopBody = { schema: "hive.stop_request/v1", stop_id: "stop-1", cause: "stop_all", by: "Sam" };

function follow(play, address, name) {
  const source = new (createEventSource((url, init) => fetch(play.url + url, init)))(address);
  closers.push(() => source.close());
  const events = [];
  let errors = 0;
  source.addEventListener(name, (event) => events.push(JSON.parse(event.data)));
  source.addEventListener("error", () => (errors += 1));
  return { events, source, errors: () => errors };
}

describe("the mission over the wire", () => {
  it("runs from the goal to the end, and a reader of the stream sees every row once", async () => {
    const play = await open();
    const log = follow(play, "/api/exec/events?after=0", "log");
    expect((await ask(play, "/api/exec/health")).status).toBe(200);
    await play.runTo((s) => s.state === "ended");
    const { body } = await ask(play, "/api/exec/state");
    checkPage(body);
    expect(body).toMatchObject({ state: "ended", end: { reason: "done" } });
    await waitFor(() => expect(log.events).toHaveLength(body.last_event));
    expect(log.events.map((row) => row.seq)).toEqual(log.events.map((_, i) => i + 1));

    const late = follow(play, `/api/exec/events?after=${body.last_event - 2}`, "log");
    await waitFor(() => expect(late.events.map((row) => row.seq)).toEqual([body.last_event - 1, body.last_event]));

    const file = await ask(play, `/api/exec/missions/${body.mission_id}/export`);
    expect(file.type).toBe("application/x-ndjson");
    expect(file.body.trim().split("\n").map((row) => JSON.parse(row))).toEqual(log.events);

    const view = await post(play, "/api/exec/views", example("executive", "view_request--kept-pictures"));
    expect(view.status).toBe(409);
    const kept = JSON.stringify(log.events).match(/"observation_id":"[^"]+"/g).map((text) => text.slice(18, -1));
    const answers = await Promise.all([...new Set(kept)].slice(0, 20).map((id) => fetch(`${play.url}/api/exec/missions/m/frames/${id}`)));
    const picture = answers.find((response) => response.status === 200);
    expect(picture.headers.get("content-type")).toBe("image/jpeg");
    expect(Buffer.from(await picture.arrayBuffer()).equals(GRAY_JPEG)).toBe(true);
  });

  it.each(listCases().map(({ id }) => id))("plays the case %s until its lines are used up", async (caseId) => {
    const play = await open({ caseId });
    const people = loadScript({ caseId }).lines.filter((line) => line.person).length;
    for (let i = 0; i < people; i += 1) await play.person();
    expect(play.requests).toHaveLength(people);
    checkPage(play.state());
    checkPage(play.fleet());
    expect(play.waitingFor()).toBeNull();
  });

  it("puts the name of the person into the answers, not the scripted one", async () => {
    const play = await open();
    await play.runTo(() => play.waitingFor()?.path === "/api/exec/missions");
    const { body } = play.waitingFor();
    await post(play, "/api/exec/missions", { ...body, operator_name: "Bo" });
    await play.runTo(() => play.waitingFor()?.path === "/api/exec/mission/approval");
    expect(play.waitingFor().body.operator_name).toBe("Bo");
  });
});

describe("the fleet and the gateways over the wire", () => {
  it("tells a stop at once on the fleet stream, and suspends the mission", async () => {
    const play = await open();
    await play.runTo(() => play.waitingFor()?.n === 167); // the rover is not stopped, and its work at the mule comes next
    const fleet = follow(play, "/api/fleet/events", "fleet");
    await waitFor(() => expect(fleet.events).toHaveLength(1));
    const answer = await post(play, "/api/gw/rover-01/stop", stopBody);
    expect(answer.status).toBe(202);
    checkPage(answer.body);
    await waitFor(() => expect(fleet.events.at(-1).robots[0].stop.value).toBe("stopping"));
    fleet.events.forEach((status) => checkPage(status));
    expect(play.state()).toMatchObject({ state: "suspended", suspend_cause: "stop_all" });
    const resume = await post(play, "/api/exec/mission/resume", act);
    expect(resume).toMatchObject({ status: 409, body: { refusal: "robot_not_ready", words: "Re-arm rover-01 first." } });
  });

  it("lets the mission go on while a robot is stopped that has no work left, as the Executive does", async () => {
    const play = await open();
    await play.runTo(() => play.waitingFor()?.n === 285); // only the drone has work left
    expect((await post(play, "/api/gw/rover-01/stop", stopBody)).status).toBe(202);
    expect(play.state()).toMatchObject({ state: "suspended" });
    expect((await post(play, "/api/exec/mission/resume", act)).status).toBe(200);
  });
});

describe("every service answers with its page", () => {
  it.each([
    ["/api/fleet"], ["/api/exec/state"], ["/api/exec/llm/slots"], ["/api/gw/drone-01/params"], ["/api/composer/robots"], ["/api/composer/runs"],
    ["/api/composer/approvals"], ["/api/composer/runs/c7"], ["/api/composer/runs/c7/bundle"], ["/api/composer/runs/c7/plan"],
    ["/api/composer/robots/mule-01/versions/1/package.json"], ["/api/composer/robots/rover-01/gaps"], ["/api/composer/robots/rover-01/drift"],
  ])("%s", async (address) => {
    const play = await open({ onboarding: "reviewing" });
    const { status, body } = await ask(play, address);
    expect(status).toBe(200);
    expect([body].flat().length).toBeGreaterThan(0);
    for (const page of [body].flat()) checkPage(page);
  });
});

describe("what the server refuses", () => {
  it("a message that does not fit its page, with words", async () => {
    const play = await open();
    const wrong = await post(play, "/api/gw/rover-01/stop", { ...stopBody, stop_id: 5 });
    expect(wrong.status).toBe(422);
    expect(wrong.body.detail).toContain("/stop_id");
    expect((await post(play, "/api/exec/missions", "{no json")).status).toBe(422);
    expect(play.fleet().robots[0].stop_cause.value).not.toBe("stop_all");
  });

  it("another page, but not its own and not the one of npm run dev", async () => {
    const play = await open();
    const from = (origin) => new Promise((resolve) => {
      http.get(`${play.url}/api/fleet`, { headers: { origin } }, (response) => resolve(response.resume().statusCode));
    });
    expect(await from("http://example.com")).toBe(403);
    expect(await from(play.url)).toBe(200);
    expect(await from("http://localhost:5173")).toBe(200);
  });

  it("an address that it does not have", async () => {
    const play = await open();
    expect(await ask(play, "/api/other")).toMatchObject({ status: 404, body: { detail: "There is no such address." } });
    expect((await ask(play, "/lichtblick/")).status).toBe(404);
    expect((await post(play, "/api/other", {})).status).toBe(404);
    expect((await ask(play, "/..%2f..%2fpackage.json")).status).toBe(404);
    expect((await ask(play, "/%E0%A4%A")).status).toBe(404);
    for (const address of ["/api/composer/runs/c7", "/api/composer/runs/c7/constructor"]) expect((await post(play, address, {})).status).toBe(404);
  });

  it("the page of the app while it is not built, in one sentence", async () => {
    const play = await open({ dist: path.join(DEV, "no-such-folder") });
    expect(await ask(play, "/")).toMatchObject({ status: 404, body: expect.stringMatching(/^The app is not built yet: .+\.$/) });
  });
});

it("gives the built app, with the right kind for each file, and nothing beside it", async () => {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), "hive-play-"));
  closers.push(() => fs.rmSync(folder, { recursive: true }));
  const dist = path.join(folder, "dist");
  fs.mkdirSync(path.join(dist, "assets"), { recursive: true });
  fs.writeFileSync(path.join(dist, "index.html"), "<title>Hive</title>");
  fs.writeFileSync(path.join(dist, "assets/worker-1.js"), "");
  fs.writeFileSync(path.join(folder, "secret.txt"), "not for the browser");
  const play = await open({ dist });
  expect(await ask(play, "/")).toEqual({ status: 200, type: "text/html; charset=utf-8", body: "<title>Hive</title>" });
  expect(await ask(play, "/assets/worker-1.js")).toEqual({ status: 200, type: "text/javascript", body: "" });
  expect((await ask(play, "/assets")).status).toBe(404);
  expect(await ask(play, "/..%2fsecret.txt")).toMatchObject({ status: 404, body: "There is no such page." });
});

describe("what a test can break", () => {
  it("takes one service down, closes its stream, and brings it back", async () => {
    const play = await open();
    const log = follow(play, "/api/exec/events", "log");
    await waitFor(() => expect(log.source.readyState).toBe(1));
    play.setDown("exec", true);
    await waitFor(() => expect(log.errors()).toBe(1));
    expect((await ask(play, "/api/exec/state")).status).toBe(502);
    expect((await ask(play, "/api/fleet")).status).toBe(200);
    play.setDown("exec", false);
    expect((await ask(play, "/api/exec/state")).status).toBe(200);
    play.setDown("rover-01", true);
    expect((await post(play, "/api/gw/rover-01/stop", stopBody)).status).toBe(502);
    expect((await post(play, "/api/gw/mule-01/stop", stopBody)).status).toBe(202);
  });

  it("refuses the next request to one address, once", async () => {
    const play = await open();
    const body = { schema: "hive.exec_refusal/v1", refusal: "planner_down", words: "The planner does not answer." };
    play.refuseNext("/api/exec/state", body);
    expect(await ask(play, "/api/exec/state")).toMatchObject({ status: 409, body });
    expect((await ask(play, "/api/exec/state")).status).toBe(200);
  });
});

it("holds a button of the calibration through the gateway", async () => {
  const play = await open({ caseId: "robot-changed", at: 700, onboarding: "calibrating" });
  const run = async () => (await ask(play, "/api/composer/runs/c7")).body;
  await waitFor(async () => expect((await run()).waits_for).toBe("start_button"));
  const command = (more) => post(play, "/api/composer/runs/c7/tests/base_motion", { schema: "hive.test_command/v1", by: "Sam", ...more });
  await command({ command: "start", watcher: "Kim" });
  const { body } = await command({ command: "done", step: 1 });
  expect(body.waits_for).toBeUndefined();
  const press = { schema: "hive.manual_hold/v1", hold_id: "h1", by: "Sam", button: body.now.hold_button, pressed: true };
  expect(await post(play, "/api/gw/rover-01/manual", press)).toMatchObject({ status: 200, body: { accepted: true } });
  expect(play.state().suspend_cause).not.toBe("manual");
});

describe("the command line", () => {
  const run = (...args) =>
    new Promise((resolve) => {
      execFile(process.execPath, [path.join(DEV, "play.mjs"), ...args], (error, out, err) => resolve({ code: error?.code ?? 0, out, err }));
    });

  it("names the 13 cases when the name is wrong", async () => {
    const { code, err } = await run("--case", "no-such");
    expect(code).toBe(1);
    expect(err).toContain('There is no case "no-such".');
    for (const { id, title } of listCases()) expect(err).toMatch(new RegExp(`${id} +${title}`));
  });

  it("says that the port is taken, and which option chooses another one", async () => {
    const { url } = await open();
    const { code, err } = await run("--port", new URL(url).port);
    expect(code).toBe(1);
    expect(err.trim()).toBe(`Port ${new URL(url).port} is taken. Stop the other program, or choose a port with --port.`);
  });
});

it("starts the app against the server, and puts everything back", async () => {
  const realFetch = globalThis.fetch;
  const app = await startApp({ hash: "#/fleet/rover-01" });
  closers.push(() => app.close());
  await app.screen.findByText(/^mission none, 3 robots/);
  expect(window.location.hash).toBe("#/fleet/rover-01");
  await waitFor(() => expect(getStore().conn.exec.up).toBe(true));
  await app.play.runTo((s) => s.state === "ended");
  await app.screen.findByText(/^mission ended, 3 robots, objects .*box_17/);
  navigator.sendBeacon("/api/gw/rover-01/stop", new Blob([JSON.stringify(stopBody)], { type: "application/json" }));
  await waitFor(() => expect(app.play.requests.at(-1)).toMatchObject({ method: "POST", path: "/api/gw/rover-01/stop", body: stopBody }));
  await closers.pop()();
  expect(globalThis.fetch).toBe(realFetch);
  expect(document.body.textContent).toBe("");
});

describe("the model faults of the play server", () => {
  const slotsOf = async (modelsFault) => {
    const play = await open({ modelsFault });
    return (await fetch(`${play.url}/api/exec/llm/slots`)).json();
  };

  it.each(MODEL_FAULTS)("shows %s as a failed check of its slots, and every slot still fits its page", async (fault) => {
    const slots = await slotsOf(fault);
    for (const slot of slots) checkPage(slot);
    const failed = slots.filter((slot) => slot.last_check?.passed === false && slot.last_check.words.length > 20);
    expect(failed.map((slot) => slot.job)).toContain("planner");
    expect(failed.some((slot) => slot.key_present === false)).toBe(fault === "no-key");
  });
});
