// @vitest-environment jsdom
// Tests the card of one thing: every fact with its state and source, the picture behind it, and the button for a view.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { means } from "../api/words.js";
import { applyChange, applyObservation, emptyWorld } from "../api/worldState.js";
import { missionLines } from "../testing/fixtures.js";
import { clock } from "../ui/text.js";
import { ObjectCard } from "./ObjectCard.jsx";

vi.mock("../live/WhyDialog.jsx", () => ({
  WhyDialog: ({ missionId, title, evidence, onClose }) => (
    <div aria-label={title} role="dialog">
      <pre>{JSON.stringify({ missionId, evidence })}</pre>
      <button onClick={onClose} type="button">
        Close
      </button>
    </div>
  ),
}));

const observations = missionLines().filter((line) => line.schema === "hive.observation/v1");
const red = observations.find((line) => line.body.subject === "box_17" && line.body.property === "color").body;
const change = missionLines().find((line) => line.n === 277).body;

const boxAfter = (n) =>
  observations.filter((line) => line.n <= n).reduce((world, line) => applyObservation(world, line.body), emptyWorld).objects.box_17;

const rowOf = (text) => screen.getByText(text).closest("li");

it("shows who saw the color, with which stream and filter, and when", () => {
  render(<ObjectCard missionId="m12" now={red.captured_at + 5} thing={boxAfter(241)} />);
  const row = within(rowOf("red"));
  const source = `seen by ${red.observer}, stream ${red.stream}, filter ${red.filter.filter_id}, ${clock(red.captured_at)}`;
  expect(row.getByText(new RegExp(source)).textContent).toContain("(5 s ago)");
  expect(row.getByText("State not reported")).toBeTruthy();
});

it("explains the state of a fact and never calls a prediction seen", () => {
  const world = observations.filter((line) => line.n <= 277).reduce((w, line) => applyObservation(w, line.body), emptyWorld);
  render(<ObjectCard missionId="m12" now={change.stored_at} thing={applyChange(world, change).objects.box_17} />);
  const row = within(rowOf("mule-01/deck"));
  expect(row.getByText("Predicted, not seen")).toBeTruthy();
  expect(row.getByText(means("perception:belief_state", "predicted"))).toBeTruthy();
  expect(row.getByText(/^worked out from what was seen by rover-01/)).toBeTruthy();
});

it("says that a score is not a probability", () => {
  const thing = { name: "box_1", facts: { class: { value: "box", state: "observed", score: 0.96, seenBy: ["rover-01"] } }, relations: {} };
  render(<ObjectCard now={1} thing={thing} />);
  expect(screen.getByText("filter score 0.96, not a probability")).toBeTruthy();
});

it("opens the picture behind a fact", () => {
  render(<ObjectCard missionId="m12" now={red.captured_at} thing={boxAfter(241)} />);
  fireEvent.click(screen.getByRole("button", { name: "Why? Color" }));
  const dialog = screen.getByRole("dialog", { name: "box_17: Color" });
  const { missionId, evidence } = JSON.parse(dialog.querySelector("pre").textContent);
  expect(missionId).toBe("m12");
  const color = boxAfter(241).facts.color;
  expect(evidence).toEqual([
    { observationId: color.observationId, robotId: "drone-01", sensor: color.stream, capturedAt: color.capturedAt, hasPicture: true },
  ]);
  fireEvent.click(within(dialog).getByRole("button", { name: "Close" }));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("asks for the picture of a belief whose observation did not reach this window", () => {
  const fact = { value: "red", state: "observed", observer: null, stream: null, observationId: "o9", hasPicture: false, seenBy: ["drone-01"], capturedAt: 5 };
  render(<ObjectCard missionId="m12" now={6} thing={{ name: "box_1", facts: { color: fact }, relations: {} }} />);
  fireEvent.click(screen.getByRole("button", { name: "Why? Color" }));
  expect(JSON.parse(screen.getByRole("dialog").querySelector("pre").textContent).evidence[0]).toMatchObject({ hasPicture: true, robotId: "drone-01" });
});

it("has no Why without a mission, and no view button for a thing without a name", () => {
  const onAskView = vi.fn();
  const { rerender } = render(<ObjectCard now={1} onAskView={onAskView} thing={boxAfter(241)} />);
  expect(screen.queryByRole("button", { name: /^Why/ })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Ask for a view" }));
  expect(onAskView).toHaveBeenCalledTimes(1);
  rerender(<ObjectCard now={1} thing={boxAfter(241)} />);
  expect(screen.queryByRole("button", { name: "Ask for a view" })).toBeNull();
});
