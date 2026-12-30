// @vitest-environment jsdom
// Tests the form that picks a model: what it sends, what it offers for each job, and the refusals beside the button.
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { example } from "../testing/fixtures.js";
import { CAMPUS_URL } from "./modelsModel.js";
import { SlotForm } from "./SlotForm.jsx";

const decide = example("executive", "model_slot--decide");
let calls;
let answer;

beforeEach(() => {
  calls = [];
  answer = (body) => ({ status: 200, body });
  vi.stubGlobal("fetch", async (path, init) => {
    const body = JSON.parse(init.body);
    calls.push({ method: init.method, path, body });
    const { status, body: said } = await answer(body);
    return { status, ok: status < 300, text: async () => JSON.stringify(said) };
  });
  setName("Sam");
});
afterEach(() => vi.unstubAllGlobals());

function open(props = {}) {
  const onSaved = vi.fn();
  const onClose = vi.fn();
  render(<SlotForm job="decide" onClose={onClose} onSaved={onSaved} slot={decide} {...props} />);
  return { onSaved, onClose };
}
const field = (name) => screen.getByLabelText(name);
const type = (name, value) => fireEvent.change(field(name), { target: { value } });
const save = () => screen.getByRole("button", { name: "Test and save" });

it("starts with the values of the slot and sends the changed page", async () => {
  const { onSaved } = open();
  expect(field("Model").value).toBe(decide.model_id);
  expect(field("Where it runs").value).toBe("campus");
  type("Model", "d3-mini");
  type("Last day of the model", "2027-01-14");
  expect(screen.getByText(/This is another model/)).toBeTruthy();
  fireEvent.click(save());
  await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1));
  expect(calls).toMatchObject([{ method: "PUT", path: "/api/exec/llm/slots/decide" }]);
  checkPage(calls[0].body);
  expect(calls[0].body).toMatchObject({ model_id: "d3-mini", ends_on: "2027-01-14", chosen_by: "Sam", endpoint: decide.endpoint });
  expect(calls[0].body).not.toHaveProperty("robot_id");
});

it("names the robot when the setting is for one robot", async () => {
  const { onSaved } = open({ robotId: "drone-01" });
  type("Thinking level", "high");
  fireEvent.click(save());
  await waitFor(() => expect(onSaved).toHaveBeenCalled());
  checkPage(calls[0].body);
  expect(calls[0].body).toMatchObject({ robot_id: "drone-01", thinking: "high" });
});

it("cannot be sent before the needed fields are filled, and says which one is missing", () => {
  open({ job: "done_judge", slot: undefined });
  expect(save().disabled).toBe(true);
  expect(screen.getByText("Type the exact name of the model.")).toBeTruthy();
  type("Model", "m1");
  expect(screen.getByText(/Type the address of the service/)).toBeTruthy();
  type("Address of the service", "https://a.b/v1");
  expect(screen.getByText("Pick where the model runs.")).toBeTruthy();
  type("Where it runs", "cloud");
  expect(save().disabled).toBe(false);
});

it("offers the desktop to the Composer's jobs but not to a robot's brain", () => {
  open();
  const places = () => [...field("Where it runs").options].map((option) => option.textContent);
  expect(places()).toEqual(["Pick a place", "Campus", "Cloud"]);
  expect(screen.getByText("Agent models stay off the desktop's graphics card.")).toBeTruthy();
});

it("offers the desktop to a job that may run there", () => {
  open({ job: "code_reader", slot: undefined });
  expect(screen.getByRole("option", { name: "Desktop" })).toBeTruthy();
  expect(screen.queryByText(/stay off the desktop/)).toBeNull();
});

it("has no field for a key", () => {
  open();
  expect(document.querySelector('input[type="password"]')).toBeNull();
  expect(screen.queryByLabelText(/key/i)).toBeNull();
});

it("says that the test runs, and takes no second click or change meanwhile", async () => {
  let finish;
  answer = (body) => new Promise((resolve) => (finish = () => resolve({ status: 200, body })));
  const { onSaved } = open();
  fireEvent.click(save());
  await screen.findByText(/The fixed test steps run now/);
  await waitFor(() => expect(calls).toHaveLength(1));
  expect(save().disabled).toBe(true);
  expect(field("Model").disabled).toBe(true);
  fireEvent.submit(screen.getByRole("form"));
  await act(async () => finish());
  expect(calls).toHaveLength(1);
  expect(onSaved).toHaveBeenCalledTimes(1);
});

it.each([
  ["check_failed", "Test step 2 of 3: a wrong answer."],
  ["model_not_allowed", "The desktop has no key for https://a.b."],
  ["wrong_state", "A mission is open. Change models after it has ended."],
])("keeps the form open and shows the words of the refusal %s", async (refusal, words) => {
  answer = () => ({ status: 409, body: { schema: "hive.exec_refusal/v1", refusal, words } });
  const { onSaved } = open();
  type("Model", "d3-mini");
  fireEvent.click(save());
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toContain(words);
  expect(alert.textContent).toContain(refusal);
  expect(field("Model").value).toBe("d3-mini");
  expect(onSaved).not.toHaveBeenCalled();
});

it("starts a new choice at the campus service, and fills in a candidate with one click", () => {
  open({ slot: undefined });
  expect(field("Address of the service").value).toBe(CAMPUS_URL);
  expect(field("Where it runs").value).toBe("campus");
  fireEvent.click(screen.getByRole("button", { name: "DeepSeek-V4.1-Flash" }));
  expect(field("Model").value).toBe("DeepSeek-V4.1-Flash");
  expect(save().disabled).toBe(false);
});

it("leaves the address open for a candidate that has none", () => {
  open({ job: "done_judge", slot: undefined });
  fireEvent.click(screen.getByRole("button", { name: "gpt-6-sol-2" }));
  expect(field("Address of the service").value).toBe("");
  expect(field("Where it runs").value).toBe("cloud");
});
