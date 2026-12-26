// @vitest-environment jsdom
// Tests the card of one job: what is known, what is not reported, Test, Change, and Google's consent.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { example } from "../testing/fixtures.js";
import { SlotCard } from "./SlotCard.jsx";

const decide = example("executive", "model_slot--decide");
const drone = example("executive", "model_slot--drone-thinks-less");
const google = example("executive", "model_slot--google-with-consent");
let calls;
let answer;

beforeEach(() => {
  calls = [];
  answer = () => ({ status: 200, body: decide });
  vi.stubGlobal("fetch", async (path, init) => {
    calls.push({ method: init.method, path, body: init.body && JSON.parse(init.body) });
    const { status, body } = await answer();
    return { status, ok: status < 300, text: async () => (body === undefined ? "" : JSON.stringify(body)) };
  });
  setName("Sam");
});
afterEach(() => vi.unstubAllGlobals());

function show(slot, props = {}) {
  const onChanged = vi.fn();
  render(<SlotCard job={slot?.job ?? "planner"} locked={null} onChanged={onChanged} robotId={slot?.robot_id} slot={slot} {...props} />);
  return onChanged;
}
const button = (name) => screen.getByRole("button", { name });
const fact = (name) => screen.getByText(name, { selector: "dt" }).nextSibling.textContent;

it("shows the model, its address, its place, its key and its last check", () => {
  show(decide);
  expect(screen.getByText(decide.model_id)).toBeTruthy();
  expect(fact("Address")).toBe(decide.endpoint);
  expect(fact("Thinking level")).toBe("max");
  expect(fact("Key")).toBe("present");
  expect(fact("Chosen by")).toBe("Sam");
  expect(fact("What the service may do with pictures and words")).toBe(decide.data_terms);
  expect(screen.getByText("Campus")).toBeTruthy();
  expect(screen.getByText("Passed")).toBeTruthy();
  expect(screen.queryByText("degraded")).toBeNull();
});

it("shows what no message says as not reported, and a missing key as missing", () => {
  const { thinking: _thinking, vendor: _vendor, data_terms: _terms, key_present: _key, last_check: _check, ...bare } = decide;
  show(bare);
  for (const name of ["Thinking level", "Maker", "Key"]) expect(fact(name)).toBe("not reported");
  expect(screen.getByText("Never tested")).toBeTruthy();
});

it("says where to add a missing key", () => {
  show({ ...decide, key_present: false });
  expect(fact("Key")).toBe("missing. Add it on the desktop.");
});

it("marks a failed check as degraded and names the last day", () => {
  show({ ...decide, ends_on: "2999-01-14", last_check: example("executive", "model_check--name-is-gone") });
  expect(screen.getByText("degraded")).toBeTruthy();
  expect(screen.getByText("The service no longer lists this name.")).toBeTruthy();
  expect(screen.getByText("This model ends on 14 Jan 2999.")).toBeTruthy();
});

it("offers a model for an empty job, and no Test", () => {
  show(undefined);
  expect(screen.getByText("No model does this job.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Test" })).toBeNull();
  fireEvent.click(button("Choose a model"));
  expect(screen.getByRole("form", { name: "Model for Planner" })).toBeTruthy();
});

it("tests the model of one robot, says so while it runs, and then asks for the list again", async () => {
  let finish;
  answer = () => new Promise((resolve) => (finish = () => resolve({ status: 200, body: drone })));
  const onChanged = show(drone);
  fireEvent.click(button("Test"));
  await screen.findByText(/The fixed test steps run now/);
  expect(button("Change").disabled).toBe(true);
  expect(calls).toMatchObject([{ method: "POST", path: "/api/exec/llm/slots/decide/test?robot_id=drone-01" }]);
  await act(async () => finish());
  expect(onChanged).toHaveBeenCalledTimes(1);
  expect(screen.queryByText(/The fixed test steps run now/)).toBeNull();
});

it("shows a refused test in place", async () => {
  answer = () => ({ status: 409, body: { schema: "hive.exec_refusal/v1", refusal: "check_failed", words: "The file cannot be read." } });
  const onChanged = show(decide);
  fireEvent.click(button("Test"));
  expect((await screen.findByRole("alert")).textContent).toContain("The file cannot be read.");
  expect(onChanged).not.toHaveBeenCalled();
});

it("goes back to the common setting for one robot only", async () => {
  answer = () => ({ status: 204 });
  const onChanged = show(drone);
  fireEvent.click(button("Use the common setting"));
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
  expect(calls).toMatchObject([{ method: "DELETE", path: "/api/exec/llm/slots/decide?robot_id=drone-01" }]);
});

it("does not offer the common setting on the common setting", () => {
  show(decide);
  expect(screen.queryByRole("button", { name: "Use the common setting" })).toBeNull();
});

it("locks every change but leaves Test open", () => {
  show(drone, { locked: "A mission is open." });
  expect(button("Change").disabled).toBe(true);
  expect(button("Change").title).toBe("A mission is open.");
  expect(button("Use the common setting").disabled).toBe(true);
  expect(button("Test").disabled).toBe(false);
});

it("asks for the consent before anybody can pick Google's model, and sends it along", async () => {
  answer = () => ({ status: 200, body: google });
  const onChanged = show(undefined, { job: "cloud_perception" });
  fireEvent.click(button("Choose a model"));
  expect(screen.queryByRole("form")).toBeNull();
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(button("Allow pictures to Google"));
  await screen.findByRole("form", { name: "Model for Cloud perception" });
  expect(calls).toEqual([]);
  const type = (name, value) => fireEvent.change(screen.getByLabelText(name), { target: { value } });
  type("Model", google.model_id);
  type("Address of the service", google.endpoint);
  type("Where it runs", "cloud");
  fireEvent.click(button("Test and save"));
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
  checkPage(calls[0].body);
  expect(calls[0].body.consent.by).toBe("Sam");
});
