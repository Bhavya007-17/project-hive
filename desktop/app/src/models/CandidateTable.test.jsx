// @vitest-environment jsdom
// Tests the candidate table with made-up rows: a score always says what it was measured with.
import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { CandidateTable } from "./CandidateTable.jsx";

vi.mock("../../../models/candidates.json", () => {
  const row = { job: "planner", address: null, cost: null, license: "MIT", picked: false };
  return {
    default: [
      { ...row, model: "scored", score: 0.5, date: "2026-12-27", test: "first test@1, made-up drawings" },
      { ...row, model: "unscored", score: null, date: null, test: null },
    ],
  };
});

it("says next to a score what the test was made of", () => {
  render(<CandidateTable />);
  const text = (name) => screen.getByText(name).closest("tr").textContent;
  expect(text("scored")).toContain("0.502026-12-27first test@1, made-up drawings");
  expect(text("unscored")).toContain("not measured");
  expect(text("unscored")).not.toContain("made-up");
});
