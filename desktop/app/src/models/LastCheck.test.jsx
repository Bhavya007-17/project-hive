// @vitest-environment jsdom
// Tests how the newest check of a model is told: never, passed and failed.
import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { example } from "../testing/fixtures.js";
import { LastCheck } from "./LastCheck.jsx";

const passes = example("executive", "model_check--a-new-version-passes");
const gone = example("executive", "model_check--name-is-gone");
const text = () => screen.getByRole("group", { name: "Last check" }).textContent;

it("says that a model was never tested, and not that it is fine", () => {
  render(<LastCheck now={passes.at} />);
  expect(screen.getByText("Never tested")).toBeTruthy();
  expect(screen.queryByText("Passed")).toBeNull();
});

it("shows a passed check with its age, its length and the version", () => {
  render(<LastCheck check={passes} now={passes.at + 250} />);
  expect(text()).toContain("Passed 4 min ago, took 41.8 s");
  expect(text()).toContain("Version: change log of 2026-12-15");
});

it("shows a failed check with the words of the service as they are", () => {
  render(<LastCheck check={gone} now={gone.at + 5} />);
  expect(text()).toContain("Failed 5 s ago, took 0.4 s");
  expect(screen.getByText(gone.words)).toBeTruthy();
});

it("writes a long test in minutes and leaves out a length that is not reported", () => {
  const { rerender } = render(<LastCheck check={{ ...passes, took_s: 190 }} now={passes.at} />);
  expect(text()).toContain("took 3 min 10 s");
  const { took_s: _took, version_seen: _version, ...short } = passes;
  rerender(<LastCheck check={short} now={passes.at} />);
  expect(text()).toBe("Passed just now");
});
