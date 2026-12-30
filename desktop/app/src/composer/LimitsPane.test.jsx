// @vitest-environment jsdom
// Tests the limits table and the margin form: only stricter, with a reason, typed in degrees for angles.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { useState } from "react";
import { beforeEach, describe, expect, it } from "vitest";
import { setName } from "../api/session.js";
import { label } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import { LimitsPane } from "./LimitsPane.jsx";

const rover = example("package", "package--rover-01");
const row = (id) => within(document.getElementById(`about-${id}`));

function Table({ seen }) {
  const [margins, setMargins] = useState([]);
  seen.margins = margins;
  const set = (id, margin) => setMargins([...margins.filter((entry) => entry.limit_id !== id), ...(margin ? [margin] : [])]);
  return <LimitsPane margins={margins} onMargin={set} pkg={rover} />;
}

function state(id, value, says) {
  fireEvent.click(screen.getByRole("button", { name: `State a margin for ${id}` }));
  fireEvent.change(row(id).getByLabelText(/^Stricter value in/), { target: { value } });
  fireEvent.change(row(id).getByLabelText("Why"), { target: { value: says } });
  fireEvent.click(row(id).getByRole("button", { name: "Add this margin" }));
}

describe("LimitsPane", () => {
  let seen;
  beforeEach(() => {
    setName("Maya");
    seen = {};
  });

  it("shows value, status and source of each limit", () => {
    render(<LimitsPane pkg={rover} />);
    expect(row("base.speed").getByText("at most 0.3 m/s")).toBeTruthy();
    expect(row("base.speed").getByText(label("package:fact_status", "unconfirmed"))).toBeTruthy();
    expect(row("base.clearance").getByText("at least 0.05 m")).toBeTruthy();
    expect(row("gripper.width").getByText("0.056 m to 0.141 m")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /State a margin/ })).toBeNull();
  });

  it("keeps a stricter value with its reason, and takes it back", () => {
    render(<Table seen={seen} />);
    state("base.speed", "0.15", "Creep until it is measured.");
    expect(seen.margins).toEqual([{ limit_id: "base.speed", value: 0.15, unit: "m/s", says: "Creep until it is measured." }]);
    expect(row("base.speed").getByText(/Your margin, not sent yet: 0.15 m\/s/)).toBeTruthy();
    fireEvent.click(row("base.speed").getByRole("button", { name: "Remove margin" }));
    expect(seen.margins).toEqual([]);
  });

  it("turns typed degrees into radians", () => {
    render(<Table seen={seen} />);
    state("base.turn_rate", "30", "Slow turns.");
    expect(seen.margins[0].value).toBeCloseTo(Math.PI / 6);
    expect(seen.margins[0].unit).toBe("rad/s");
  });

  it("says what is wrong and keeps the form open", () => {
    render(<Table seen={seen} />);
    state("base.speed", "0.4", "Faster.");
    expect(screen.getByRole("alert").textContent).toBe("The value must be lower than 0.3 m/s.");
    expect(row("base.speed").getByLabelText("Why").value).toBe("Faster.");
    expect(seen.margins).toEqual([]);
    fireEvent.click(row("base.speed").getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("offers no margin on a limit with two ends", () => {
    render(<Table seen={seen} />);
    expect(screen.queryByRole("button", { name: "State a margin for gripper.width" })).toBeNull();
    expect(row("gripper.width").getByText(/A margin cannot say which end it means/)).toBeTruthy();
  });

  it("says when there are no limits", () => {
    render(<LimitsPane pkg={{ ...rover, limits: [] }} />);
    expect(screen.getByText("No limits found")).toBeTruthy();
  });
});
