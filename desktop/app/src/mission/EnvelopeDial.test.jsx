// @vitest-environment jsdom
// Tests the dial: its start, its budgets, the locked row and an unknown class.
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { margin, means, values } from "../api/words.js";
import { EnvelopeDial, startAllow } from "./EnvelopeDial.jsx";

const title = (name) => means("executive:envelope_class", name);
const row = (name) => screen.getByRole("switch", { name: title(name) });
const isOn = (name) => row(name).getAttribute("aria-checked") === "true";

function Host({ start = startAllow(), ...rest }) {
  const [value, setValue] = useState(start);
  return (
    <>
      <EnvelopeDial onChange={setValue} value={value} {...rest} />
      <output>{value.join(",")}</output>
    </>
  );
}

describe("EnvelopeDial", () => {
  it("draws every class of the list and starts as the list says", () => {
    render(<Host />);
    expect(screen.getAllByRole("switch")).toHaveLength(values("executive:envelope_class").length);
    expect(isOn("next_stage")).toBe(true);
    expect(isOn("extra_look")).toBe(true);
    expect(isOn("repeat_after_look")).toBe(false);
    expect(isOn("other_robot_looks")).toBe(false);
  });

  it("turns a class on and off", () => {
    render(<Host />);
    expect(row("repeat_after_look").textContent).toBe("ask me");
    fireEvent.click(row("repeat_after_look"));
    expect(row("repeat_after_look").textContent).toBe("without asking");
    expect(document.querySelector("output").textContent).toContain("repeat_after_look");
    fireEvent.click(row("next_stage"));
    expect(document.querySelector("output").textContent).not.toContain("next_stage");
  });

  it("keeps the class that is always on", () => {
    render(<Host start={[]} />);
    expect(isOn("reorder")).toBe(true);
    expect(row("reorder").disabled).toBe(true);
  });

  it("shows the budget of the list, and what is left once the mission runs", () => {
    const { rerender } = render(<Host />);
    const li = () => row("repeat_after_look").closest("li").textContent;
    expect(li()).toContain(`at most ${margin("M-budget-look-repeat").start} times`);
    expect(row("extra_look").closest("li").textContent).toContain("at most 1 time");
    expect(row("next_stage").closest("li").textContent).not.toContain("at most");
    rerender(<Host budgets={[{ margin: "M-budget-look-repeat", left: 0 }]} />);
    expect(li()).toContain("0 times left");
  });

  it("always asks for a class it does not know", () => {
    render(<Host start={["next_stage", "paint_the_box"]} />);
    const unknown = screen.getAllByRole("switch").at(-1);
    expect(unknown.textContent).toBe("always ask");
    expect(unknown.disabled).toBe(true);
  });

  it("can be locked as a whole", () => {
    render(<Host disabled />);
    for (const one of screen.getAllByRole("switch")) expect(one.disabled).toBe(true);
  });
});
