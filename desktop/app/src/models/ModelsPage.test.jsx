// @vitest-environment jsdom
// Tests the whole page against the model settings of the play server: jobs, changes, consent, lock and a dead Executive.
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { createModels } from "../../dev/models.mjs";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { getStore, setSlices } from "../api/store.js";
import { values } from "../api/words.js";
import { example, logEvents, missionStateAt } from "../testing/fixtures.js";
import { candidatesFor } from "./modelsModel.js";
import ModelsPage from "./ModelsPage.jsx";

let state;
let answers;
let calls;

beforeEach(() => {
  state = undefined;
  calls = [];
  const play = createModels({ now: () => 1798112000, missionState: () => state });
  answers = (request) => play.handle(request);
  vi.stubGlobal("fetch", async (path, { method, body }) => {
    const url = new URL(path, "http://localhost");
    const page = body && JSON.parse(body);
    calls.push(`${method} ${path}`);
    if (page) checkPage(page);
    const { status, body: said } = answers({ method, path: url.pathname, query: url.searchParams, body: page });
    return { status, ok: status < 300, text: async () => (said === undefined ? "" : JSON.stringify(said)) };
  });
  setName("Sam");
});
afterEach(() => vi.unstubAllGlobals());

const execConn = (up, since = 1798112000) => ({ conn: { ...getStore().conn, exec: { up, since } } });
const button = (name, where = screen) => where.getByRole("button", { name });
const group = (name) => within(screen.getByRole("region", { name }));
async function open() {
  render(<ModelsPage />);
  await screen.findByRole("region", { name: "Robot brain" });
}

it("shows one place for every job, and a robot's own setting beside the common one", async () => {
  await open();
  for (const { means } of values("executive:model_job")) expect(screen.getAllByText(means).length).toBeGreaterThan(0);
  const brain = group("Robot brain");
  expect(brain.getByText("DeepSeek-V4.1-Flash-thinking-max")).toBeTruthy();
  expect(brain.getByText("Decide for drone-01")).toBeTruthy();
  expect(group("Planner").getByText("No model does this job.")).toBeTruthy();
});

it("lists every candidate with its score, cost and license", async () => {
  await open();
  const table = within(screen.getByRole("region", { name: "Candidates" }));
  const rows = table.getAllByRole("row").slice(1);
  expect(rows.length).toBe(values("executive:model_job").flatMap(({ value }) => candidatesFor(value)).length);
  expect(table.getByText("GLM-5.3").closest("tr").textContent).toMatch(/Code checker.*free on the campus service.*license/);
});

it("says that it is loading before the first answer", async () => {
  render(<ModelsPage />);
  expect(screen.getByText("Loading the models.")).toBeTruthy();
  await waitFor(() => expect(screen.queryByText("Loading the models.")).toBeNull());
});

it("adds a setting for one robot, starting from the common one", async () => {
  await open();
  const brain = group("Robot brain");
  fireEvent.click(button("Add a setting for one robot", brain));
  expect(brain.queryByRole("button", { name: "drone-01" })).toBeNull();
  fireEvent.click(button("mule-01", brain));
  expect(brain.getByLabelText("Model").value).toBe("DeepSeek-V4.1-Flash-thinking-max");
  fireEvent.change(brain.getByLabelText("Model"), { target: { value: "DeepSeek-V4.1-Flash" } });
  fireEvent.click(button("Test and save", brain));
  expect(await brain.findByText("Decide for mule-01")).toBeTruthy();
  await waitFor(() => expect(brain.getAllByText("DeepSeek-V4.1-Flash")).toHaveLength(2));
  expect(brain.queryByRole("form")).toBeNull();
});

it("keeps the old model when the new one fails its test", async () => {
  await open();
  const brain = group("Robot brain");
  fireEvent.click(brain.getAllByRole("button", { name: "Change" })[0]);
  fireEvent.change(brain.getByLabelText("Model"), { target: { value: "fails" } });
  fireEvent.click(button("Test and save", brain));
  expect((await brain.findByRole("alert")).textContent).toContain("check_failed");
  fireEvent.click(button("Cancel", brain));
  expect(brain.getByText("DeepSeek-V4.1-Flash-thinking-max")).toBeTruthy();
});

it("shows who allowed pictures to Google, and takes the consent back", async () => {
  await open();
  const banner = screen.getByRole("region", { name: "Pictures to Google" });
  expect(banner.textContent).toMatch(/Pictures from the lab go to Google\. Allowed by Sam on \d+ Dec 2026\./);
  fireEvent.click(button("Take back the consent"));
  await waitFor(() => expect(screen.queryByRole("region", { name: "Pictures to Google" })).toBeNull());
  expect(calls).toContain("DELETE /api/exec/llm/slots/cloud_perception");
  expect(await group("Perception").findByText("No model does this job.")).toBeTruthy();
});

it("locks changes while a mission runs, and opens them when it is suspended", async () => {
  setSlices({ mission: missionStateAt(33) });
  await open();
  expect(screen.getByText(/A mission is open/)).toBeTruthy();
  for (const name of ["Change", "Choose a model", "Add a setting for one robot", "Take back the consent"]) {
    for (const found of screen.getAllByRole("button", { name })) expect(found.disabled).toBe(true);
  }
  for (const found of screen.getAllByRole("button", { name: "Test" })) expect(found.disabled).toBe(false);
  act(() => setSlices({ mission: example("executive", "mission_state--suspended") }));
  expect(screen.queryByText(/A mission is open/)).toBeNull();
  expect(screen.getAllByRole("button", { name: "Change" })[0].disabled).toBe(false);
});

it("shows the refusal when a mission starts after the page was read", async () => {
  await open();
  state = "executing";
  fireEvent.click(button("Take back the consent"));
  expect((await screen.findByRole("alert")).textContent).toContain("wrong_state");
  expect(screen.getByRole("region", { name: "Pictures to Google" })).toBeTruthy();
});

it("says that the Executive is down, keeps what it knew, and reads again when it is back", async () => {
  setSlices(execConn(true));
  await open();
  const works = answers;
  answers = () => ({ status: 502 });
  act(() => setSlices(execConn(false)));
  expect(await screen.findByText("The Executive does not answer.")).toBeTruthy();
  expect(group("Robot brain").getByText("DeepSeek-V4.1-Flash-thinking-max")).toBeTruthy();
  answers = works;
  const before = calls.length;
  act(() => setSlices(execConn(true)));
  await waitFor(() => expect(screen.queryByText("The Executive does not answer.")).toBeNull());
  expect(calls.length).toBeGreaterThan(before);
});

it("offers another try when the first answer never came", async () => {
  const works = answers;
  answers = () => ({ status: 502 });
  render(<ModelsPage />);
  await screen.findByText("The Executive does not answer.");
  expect(screen.queryByRole("region", { name: "Robot brain" })).toBeNull();
  answers = works;
  fireEvent.click(button("Try again"));
  expect(await screen.findByRole("region", { name: "Robot brain" })).toBeTruthy();
});

it("says what to do when no job has a model", async () => {
  answers = () => ({ status: 200, body: [] });
  await open();
  expect(screen.getByText(/No job has a model yet/)).toBeTruthy();
  expect(screen.getAllByRole("button", { name: "Choose a model" })).toHaveLength(values("executive:model_job").length);
});

it("reads the list again when the log says that a model was checked", async () => {
  await open();
  const before = calls.length;
  act(() => setSlices({ log: [{ ...logEvents()[0], event: "model_checked" }] }));
  await waitFor(() => expect(calls.length).toBe(before + 1));
});

it("shows a test that ran without a mission, which no log row tells", async () => {
  vi.useFakeTimers();
  const { last_check, ...untested } = example("executive", "model_slot--decide");
  let slot = untested;
  answers = () => ({ status: 200, body: [slot] });
  render(<ModelsPage />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  expect(screen.getByText("Never tested")).toBeTruthy();
  slot = { ...untested, last_check: { ...last_check, passed: false, words: "The service does not answer." } };
  await act(() => vi.advanceTimersByTimeAsync(11_000));
  expect(screen.queryByText("Never tested")).toBeNull();
  expect(screen.getByText("degraded")).toBeTruthy();
});

it("does not ask again by itself while the Executive is down", async () => {
  vi.useFakeTimers();
  answers = () => ({ status: 502 });
  render(<ModelsPage />);
  await act(() => vi.advanceTimersByTimeAsync(0));
  const before = calls.length;
  await act(() => vi.advanceTimersByTimeAsync(60_000));
  expect(calls).toHaveLength(before);
  expect(screen.getByText("The Executive does not answer.")).toBeTruthy();
});

it("lists the fixed numbers, read only", async () => {
  await open();
  const numbers = group("Fixed numbers");
  expect(numbers.queryByRole("table")).toBeNull();
  fireEvent.click(button(/Fixed numbers/));
  expect(screen.getByText(/Who signed them is not reported/)).toBeTruthy();
  const rows = within(numbers.getByRole("table")).getAllByRole("row");
  expect(rows).toHaveLength(values("executive:margin").length + 1);
  const row = rows.find((found) => found.textContent.includes("M-dwell-lidar"));
  expect(row.textContent).toContain("2 to 3");
  expect(numbers.getByRole("table").querySelector("input")).toBeNull();
});
