// @vitest-environment jsdom
// The picture behind a proof: shown when it is kept, and plain words when it is not.
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { clock } from "../ui/text.js";
import { WhyDialog } from "./WhyDialog.jsx";

const seen = { observationId: "obs-1", robotId: "drone-01", sensor: "down camera", capturedAt: 1000, hasPicture: true };
const show = (evidence, onClose = () => {}) => render(<WhyDialog evidence={evidence} missionId="m12" onClose={onClose} title="m12 T3: evidence" />);

it("shows the picture of the mission folder with the robot, the sensor and the time", () => {
  show([seen]);
  expect(screen.getByRole("dialog", { name: "m12 T3: evidence" })).toBeTruthy();
  expect(screen.getByRole("img").getAttribute("src")).toBe("/api/exec/missions/m12/frames/obs-1");
  expect(screen.getByText(`drone-01, down camera, ${clock(1000)}`)).toBeTruthy();
});

it("says so when the picture is not in the folder", () => {
  show([seen]);
  fireEvent.error(screen.getByRole("img"));
  expect(screen.queryByRole("img")).toBeNull();
  expect(screen.getByText("The picture is not in the mission folder.")).toBeTruthy();
});

it.each([
  ["lidar", "Seen by the lidar. There is no picture."],
  ["scan", "Seen by the lidar. There is no picture."],
  ["depth", "There is no picture."],
])("asks for no picture when none of the %s stream is kept", (sensor, words) => {
  show([{ observationId: "obs-2", robotId: "rover-01", sensor, capturedAt: 1000, hasPicture: false }]);
  expect(screen.queryByRole("img")).toBeNull();
  expect(screen.getByText(words)).toBeTruthy();
});

it("shows where a state was read, without a picture", () => {
  show([{ robotId: "rover-01", sensor: "gripper", hasPicture: false, words: "Read from gripper.gap_m." }]);
  expect(screen.getByText("Read from gripper.gap_m.")).toBeTruthy();
  expect(screen.getByText("There is no picture.")).toBeTruthy();
});

it("works for an observation that names nothing else, and for no evidence", () => {
  const { unmount } = show([{ observationId: "obs-3", hasPicture: true }]);
  expect(screen.getByAltText("What the robot saw, observation obs-3")).toBeTruthy();
  unmount();
  show([]);
  expect(screen.getByText("Nothing was seen for this yet.")).toBeTruthy();
});

it("closes with its button", () => {
  const close = vi.fn();
  show([seen], close);
  fireEvent.click(screen.getByRole("button", { name: "Close" }));
  expect(close).toHaveBeenCalledOnce();
});
