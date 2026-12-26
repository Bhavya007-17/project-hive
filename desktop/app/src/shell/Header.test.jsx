// @vitest-environment jsdom
// The top bar, and the frame around it: every tab keeps the header, and STOP ALL works whatever is down.
import fs from "node:fs";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { postStop } from "../api/gateway.js";
import { getName, setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { closeStopRun } from "../stop/useStop.js";
import { example, fleetStatus, logEvents, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { getTheme, setTheme } from "../ui/theme.js";
import { Header } from "./Header.jsx";
import { liveStatus } from "./status.js";

vi.mock("../api/gateway.js", () => ({ GATEWAYS: ["rover-01", "mule-01", "drone-01"], postStop: vi.fn() }));
vi.mock("../mission/MissionTab.jsx", () => ({ default: () => <p>mission screen</p> }));
vi.mock("../fleet/FleetTab.jsx", () => ({ default: ({ robotId }) => <p>fleet screen {robotId}</p> }));
vi.mock("../map/MapTab.jsx", () => ({ default: ({ chosen }) => <p>map screen {chosen}</p> }));
vi.mock("../composer/ComposerTab.jsx", () => ({ default: ({ parts }) => <p>composer screen {parts.join("/")}</p> }));
vi.mock("../models/ModelsPage.jsx", () => ({ default: () => <p>models screen</p> }));

/* App imports the five screens. Vite cannot load it while one of their files is missing, even when a test replaces them. */
const SCREENS = ["mission/MissionTab", "fleet/FleetTab", "map/MapTab", "composer/ComposerTab", "models/ModelsPage"];
const appTest = test.skipIf(!SCREENS.every((name) => fs.existsSync(`src/${name}.jsx`)));

async function renderApp() {
  const { default: App } = await import("../App.jsx");
  return render(<App />);
}

const conn = (exec, fleet) => ({ ...getStore().conn, exec: { up: exec, since: 0 }, fleet: { up: fleet, since: 0 } });
const button = (name) => screen.getByRole("button", { name });

beforeEach(() => {
  postStop.mockReset();
  postStop.mockImplementation(() => new Promise(() => {}));
});
afterEach(() => {
  act(() => closeStopRun());
  setTheme("dark");
  window.history.replaceState(null, "", "/");
});

const base = {
  tab: "mission",
  mission: null,
  sim: false,
  live: { ok: true, text: "The Executive and the fleet service answer.", down: [] },
  moving: null,
  name: "Sam",
  onName: () => {},
  waiting: { items: [], blocked: false },
  stopRun: null,
};

test("shows the mission, the right to move, the SIM tag and the open tab", () => {
  const mission = missionStateAt(33);
  render(<Header {...base} mission={mission} moving="rover-01" now={1842} sim startedAt={1000} tab="fleet" />);
  expect(screen.getByTestId("mission-pill").textContent).toBe("m12, Executing, 14 min 2 s");
  expect(screen.getByText("moving: rover-01")).toBeTruthy();
  expect(screen.getByText("SIM")).toBeTruthy();
  expect(button("Fleet").getAttribute("aria-current")).toBe("page");
  expect(button("Mission").getAttribute("aria-current")).toBeNull();
});

test("without a mission there is no pill, and nobody has the right to move", () => {
  const { rerender } = render(<Header {...base} />);
  expect(screen.queryByTestId("mission-pill")).toBeNull();
  expect(screen.queryByText("SIM")).toBeNull();
  expect(screen.getByText("nobody has the right to move")).toBeTruthy();
  rerender(<Header {...base} moving={undefined} />);
  expect(screen.queryByText("nobody has the right to move")).toBeNull();
});

test("the LIVE mark says in words what is down", () => {
  const { rerender } = render(<Header {...base} />);
  expect(screen.getByRole("status").getAttribute("aria-label")).toMatch(/^LIVE: /);
  rerender(<Header {...base} live={liveStatus(conn(false, false), false)} />);
  expect(screen.getByRole("status").getAttribute("aria-label")).toMatch(/^NOT LIVE: The Executive does not answer/);
  expect(screen.getByTestId("live-list").textContent).toContain("The fleet service does not answer.");
});

test("the bell counts, lists and opens what waits", () => {
  const items = [
    { id: "plan-1", kind: "approval", title: "A plan waits for your approval", words: "Plan 1.", route: ["mission"] },
    { id: "stop-rover-01-13", kind: "stop", title: "rover-01 was stopped", words: "The physical stop.", route: ["fleet", "rover-01"] },
  ];
  const { rerender } = render(<Header {...base} waiting={{ items, blocked: true }} />);
  expect(screen.getByTestId("waiting-count").textContent).toBe("2");
  fireEvent.click(button("Waiting for you: 2"));
  const list = screen.getByRole("region", { name: "Waiting for you" });
  expect(within(list).getByText("Notifications are off in this browser.")).toBeTruthy();
  fireEvent.click(within(list).getByRole("button", { name: /rover-01 was stopped/ }));
  expect(window.location.hash).toBe("#/fleet/rover-01");
  expect(screen.queryByRole("region", { name: "Waiting for you" })).toBeNull();

  rerender(<Header {...base} />);
  expect(screen.queryByTestId("waiting-count")).toBeNull();
  fireEvent.click(button("Nothing waits for you"));
  expect(screen.getByText("Nothing waits for you.")).toBeTruthy();
  fireEvent.pointerDown(document.body);
  expect(screen.queryByText("Nothing waits for you.")).toBeNull();
});

test("theme, gear and name", () => {
  const onName = vi.fn();
  render(<Header {...base} onName={onName} tab="models" />);
  fireEvent.click(button("Switch to light theme"));
  expect(getTheme()).toBe("light");
  expect(button("Models").getAttribute("aria-current")).toBe("page");
  fireEvent.click(button("Mission"));
  fireEvent.click(button("Models"));
  expect(window.location.hash).toBe("#/models");
  fireEvent.click(button("Sam"));
  expect(onName).toHaveBeenCalledTimes(1);
});

appTest("the app opens on the Mission tab, asks for the name, and STOP ALL works before it is given", async () => {
  setSlices({ conn: conn(false, false) });
  await renderApp();
  expect(screen.getByText("mission screen")).toBeTruthy();
  expect(screen.getByRole("dialog")).toBeTruthy();
  const stop = button("STOP ALL");
  expect(stop.disabled).toBe(false);
  expect(stop.title).toBe("software stop, not an emergency stop. Key: Esc");
  fireEvent.click(stop);
  expect(postStop.mock.calls.map(([robotId]) => robotId)).toEqual(["rover-01", "mule-01", "drone-01"]);
  const results = screen.getByRole("status", { name: "STOP ALL results" });
  expect(results.textContent).toContain("stop sent");
  expect(results.textContent).not.toContain("stopped");
  fireEvent.click(button("Close STOP ALL results"));
  expect(screen.queryByRole("status", { name: "STOP ALL results" })).toBeNull();
});

appTest("Escape is STOP ALL inside the name dialog, and does not close it", async () => {
  await renderApp();
  fireEvent.keyDown(screen.getByLabelText("Your name"), { key: "Escape" });
  expect(postStop).toHaveBeenCalledTimes(3);
  expect(screen.getByRole("dialog")).toBeTruthy();
});

appTest("the header follows the store, and the name can be changed from it", async () => {
  setName("Sam");
  setSlices({
    conn: conn(true, true),
    mission: missionStateAt(333),
    log: logEvents(),
    plans: [missionPlan()],
    fleet: fleetStatus({ "rover-01": { clock: "sim" } }),
  });
  await renderApp();
  const log = logEvents();
  const at = (event) => log.find((row) => row.event === event).at;
  const minutes = Math.floor((at("ended") - at("mission_created")) / 60);
  expect(screen.getByTestId("mission-pill").textContent).toContain(`m12, Ended, ${minutes} min`);
  expect(screen.getByText("SIM")).toBeTruthy();

  act(() => setSlices({ mission: example("executive", "mission_state--gripping") }));
  expect(screen.getByText("moving: rover-01")).toBeTruthy();
  act(() => setSlices({ conn: conn(false, true) }));
  expect(screen.queryByText("moving: rover-01")).toBeNull();

  fireEvent.click(button("Sam"));
  fireEvent.change(screen.getByLabelText("Your name"), { target: { value: "Ana" } });
  fireEvent.click(button("Go on"));
  expect(getName()).toBe("Ana");
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(button("Ana")).toBeTruthy();
});

appTest("each address opens its screen, and the skip link keeps the address", async () => {
  setName("Sam");
  window.history.replaceState(null, "", "#/fleet/rover-01");
  await renderApp();
  expect(screen.getByText("fleet screen rover-01")).toBeTruthy();
  fireEvent.click(screen.getByText("Skip to content"));
  expect(document.activeElement.id).toBe("main");
  expect(window.location.hash).toBe("#/fleet/rover-01");
  for (const [hash, text] of [
    ["#/map/box_17", "map screen box_17"],
    ["#/composer/run/c7/tests", "composer screen run/c7/tests"],
    ["#/models", "models screen"],
    ["#/mission", "mission screen"],
  ]) {
    window.location.hash = hash;
    await waitFor(() => expect(screen.getByText(text)).toBeTruthy(), { interval: 5 });
  }
});
