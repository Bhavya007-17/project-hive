// @vitest-environment jsdom
// The floor check: open with the broken rules, folded when everything fits.
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { margin, means, values } from "../api/words.js";
import { logEvents } from "../testing/fixtures.js";
import { ArenaCard } from "./ArenaCard.jsx";

const report = logEvents().find((event) => event.event === "arena_checked").message;
const rules = values("executive:arena_rule");

it("folds the rules away when the floor fits", () => {
  render(<ArenaCard report={{ ...report, verdict: "proved" }} />);
  expect(screen.getByText("The floor fits the rules")).toBeTruthy();
  expect(screen.queryByRole("listitem")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /Rules/ }));
  expect(screen.getAllByRole("listitem")).toHaveLength(report.rules.length);
});

it.each([
  ["failed", "The floor does not fit the rules", "Failed", "text-danger"],
  ["unproven", "It is not shown yet that the floor fits the rules", "Unproven", "text-warn"],
])("shows a rule that is %s at once", (verdict, title, word, tone) => {
  const entry = { rule: rules[0].value, verdict, about: ["obj-0003"], words: "Move obj-0003." };
  render(<ArenaCard report={{ ...report, verdict, rules: [entry] }} />);
  expect(screen.getByText(title)).toBeTruthy();
  expect(screen.getByText(word).className).toContain(tone);
  expect(screen.getByText("About: obj-0003")).toBeTruthy();
  expect(screen.getByText("Move obj-0003.")).toBeTruthy();
});

it("shows every rule of the list with its measured value in its own unit", () => {
  const all = rules.map(({ value }) => ({ rule: value, verdict: "failed", value: 2 }));
  render(<ArenaCard report={{ ...report, verdict: "failed", rules: all }} />);
  const items = screen.getAllByRole("listitem");
  rules.forEach((rule, i) => {
    expect(items[i].textContent).toContain(means("executive:arena_rule", rule.value));
    const unit = rule.margin ? ` ${margin(rule.margin).unit}` : "";
    expect(items[i].textContent).toContain(`Measured 2${unit}`);
  });
});

it("draws nothing without a report", () => {
  expect(render(<ArenaCard report={undefined} />).container.innerHTML).toBe("");
});
