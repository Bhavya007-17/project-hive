// @vitest-environment jsdom
// Tests who must be named before a test starts, and what is sent on.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { example } from "../testing/fixtures.js";
import { StartTest } from "./StartTest.jsx";

const [still, moving] = example("onboarding", "test_plan--rover").tests;
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const button = (name) => screen.getByRole("button", { name });
const click = (name) => act(async () => fireEvent.click(button(name)));

it("starts a test that moves nothing without a name", async () => {
  const onStart = vi.fn(async () => {});
  render(<StartTest name="Sam" onStart={onStart} test={still} />);
  expect(screen.queryByRole("textbox")).toBeNull();
  await click("Start test");
  expect(onStart).toHaveBeenCalledWith({});
});

it("starts a moving test only with a second person at the physical stop", async () => {
  const onStart = vi.fn(async () => {});
  render(<StartTest name="Sam" onStart={onStart} test={moving} />);
  expect(button("Start test").disabled).toBe(true);
  expect(screen.getByText("Name the person at the physical stop.")).toBeTruthy();
  type("Person at the physical stop", "SAM");
  expect(button("Start test").disabled).toBe(true);
  expect(screen.getByText(/must be somebody else than you/)).toBeTruthy();
  type("Person at the physical stop", " Leo ");
  await click("Start test");
  expect(onStart).toHaveBeenCalledWith({ watcher: "Leo" });
});

it("asks for the pilot of a flight, and the button says so", async () => {
  const onStart = vi.fn(async () => {});
  render(<StartTest name="Sam" onStart={onStart} test={{ ...moving, pilot: true }} />);
  type("Person at the physical stop", "Leo");
  expect(button("Pilot ready").disabled).toBe(true);
  type("Safety pilot with the radio", "Mia");
  await click("Pilot ready");
  expect(onStart).toHaveBeenCalledWith({ watcher: "Leo", pilot: "Mia" });
});

it("shows a refusal beside the button and stays usable", async () => {
  const onStart = async () => {
    throw Object.assign(new Error("no"), { words: "The run waits for something else first.", code: "waiting" });
  };
  render(<StartTest name="Sam" onStart={onStart} test={still} />);
  await click("Start test");
  expect(screen.getByRole("alert").textContent).toContain("The run waits for something else first.");
  expect(button("Start test").disabled).toBe(false);
});

it("is off while the Composer does not answer", () => {
  render(<StartTest disabled name="Sam" onStart={() => {}} test={still} />);
  expect(button("Start test").disabled).toBe(true);
});
