// @vitest-environment jsdom
// Tests the facts: grouped by part, each with its status and source, and a hidden value that stays hidden.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { label } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import { FactsPane } from "./FactsPane.jsx";

const rover = example("package", "package--rover-01");
const input = { id: "code1", kind: "code", path: "src", commit: "4f1c".repeat(10) };
const withFacts = (facts) => ({ ...rover, inputs: [input], facts });
const line = { kind: "code_line", input: "code1", file: "src/base_driver.py", lines: [88, 90], quote: "speed = 0.3" };
const fact = (change) => ({ id: "base.thing", kind: "wheelbase", value: 1, unit: "m", status: "confirmed", sources: [line], ...change });

describe("FactsPane", () => {
  it("shows every fact of the rover under its part", () => {
    render(<FactsPane pkg={rover} />);
    for (const { id } of rover.facts) expect(document.getElementById(`about-${id}`)).toBeTruthy();
    const row = within(document.getElementById("about-base.wheelbase"));
    expect(row.getByText("0.16 m")).toBeTruthy();
    expect(row.getByText(label("package:fact_status", "unconfirmed"))).toBeTruthy();
    expect(row.getByText("No source yet.")).toBeTruthy();
    expect(row.getByText("Hint, not a source: Read from the CAD.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: label("package:part_kind", "wrist_camera") })).toBeTruthy();
  });

  it("names the lines and the commit, and opens the quote", () => {
    render(<FactsPane pkg={withFacts([fact()])} />);
    expect(screen.getByText("base_driver.py:88-90")).toBeTruthy();
    expect(screen.getByText(/commit 4f1c4f1c4f1c/)).toBeTruthy();
    expect(screen.queryByText("speed = 0.3")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show the lines" }));
    expect(screen.getByText("speed = 0.3")).toBeTruthy();
  });

  it("never shows a hidden value, its lines or its hint", () => {
    const secret = fact({ id: "base.wifi_password", value: "hunter2", unit: undefined, hint: "hunter2?", sources: [{ ...line, quote: "pw: hunter2" }] });
    render(<FactsPane pkg={withFacts([secret])} />);
    expect(screen.getByText("present")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Show the lines" })).toBeNull();
    expect(document.body.innerHTML).not.toContain("hunter2");
  });

  it("names the rule of a worked-out fact, and both sources of a conflict", () => {
    const worked = fact({ id: "base.a", sources: [], derived_from: { rule: "stop_distance", facts: ["base.speed", "base.brake"] } });
    const both = fact({ id: "base.b", status: "conflict", sources: [line, { ...line, file: "config/base.yaml", lines: [4, 4] }] });
    render(<FactsPane pkg={withFacts([worked, both])} />);
    expect(screen.getByText("Worked out by the rule stop_distance from base.speed, base.brake.")).toBeTruthy();
    expect(screen.getByText("base_driver.py:88-90")).toBeTruthy();
    expect(screen.getByText("base.yaml:4")).toBeTruthy();
  });

  it("shows the shared examples of a measured and a stated source", () => {
    const measured = example("package", "source--measured");
    const stated = example("package", "source--stated-margin");
    render(<FactsPane pkg={withFacts([fact({ id: "base.m", sources: [measured, stated] })])} />);
    expect(screen.getByText(new RegExp(`in run ${measured.run_id}`))).toBeTruthy();
    expect(screen.getByText(`Stated by ${stated.stated_by}`)).toBeTruthy();
  });

  it("says when there are no facts", () => {
    render(<FactsPane pkg={withFacts([])} />);
    expect(screen.getByText("No facts yet")).toBeTruthy();
  });
});
