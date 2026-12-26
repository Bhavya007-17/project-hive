// @vitest-environment jsdom
// Tests the panes for gaps, skills, streams and remote control with the shared packages.
import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { label } from "../api/words.js";
import { example } from "../testing/fixtures.js";
import { GapsPane } from "./GapsPane.jsx";
import { RemotePane } from "./RemotePane.jsx";
import { SkillsPane } from "./SkillsPane.jsx";
import { StreamsPane } from "./StreamsPane.jsx";

const rover = example("package", "package--rover-01");
const drone = example("package", "package--drone-01");
const report = example("onboarding", "gap_report--rover");
const rowOf = (text) => within(screen.getByText(text).closest("li"));

describe("GapsPane", () => {
  it("puts the gap that stops every motion first and says what closes it", () => {
    render(<GapsPane gaps={report.gaps} />);
    const [first, second] = screen.getAllByRole("listitem");
    expect(first.textContent).toContain("The command timeout of the base is off.");
    expect(first.textContent).toContain("Stops every motion. The robot's owner closes it.");
    expect(second.textContent).toContain("Stops nothing. A live test closes it.");
  });

  it("names the blocked skills, and says when nothing is open", () => {
    const { rerender } = render(<GapsPane gaps={[{ ...report.gaps[0], blocks: "skills", skills: ["pick"] }]} />);
    expect(screen.getByText(/Stops: Pick\./)).toBeTruthy();
    rerender(<GapsPane gaps={[]} />);
    expect(screen.getByText("No open gaps")).toBeTruthy();
  });
});

describe("SkillsPane", () => {
  it("shows the state of each skill and the gap that blocks it", () => {
    render(<SkillsPane pkg={rover} />);
    for (const card of rover.skills) {
      const row = rowOf(label("package:skill", card.skill));
      expect(row.getByText(label("package:skill_state", card.state))).toBeTruthy();
      const blocking = rover.gaps.filter((gap) => gap.blocks === "skills" && gap.skills?.includes(card.skill));
      expect(row.queryAllByText(/^Blocked: /)).toHaveLength(blocking.length);
    }
  });

  it("puts a gap that stops every motion on top, and lists what the body cannot do", () => {
    render(<SkillsPane pkg={{ ...rover, gaps: [report.gaps[1]], skills: [], cannot: ["It cannot see color."] }} />);
    expect(screen.getByText("No motion at all: The command timeout of the base is off.")).toBeTruthy();
    expect(screen.getByText("It cannot see color.")).toBeTruthy();
    expect(screen.getByText("No skills found")).toBeTruthy();
  });
});

describe("StreamsPane", () => {
  it("shows the topic, the rate, the size and what a stream may prove", () => {
    render(<StreamsPane pkg={rover} />);
    const row = rowOf("lidar");
    expect(row.getByText("/rover_01/unilidar/cloud")).toBeTruthy();
    expect(row.getByText("12.3 Hz")).toBeTruthy();
    expect(row.getByText(/^2,?188 kB\/s$/)).toBeTruthy();
    expect(row.getByText("when it reaches the robot's computer")).toBeTruthy();
    const { can_prove } = rover.streams.find((card) => card.id === "lidar");
    expect(row.getByText(can_prove.map((what) => label("perception:property", what)).join(", "))).toBeTruthy();
  });

  it("names a flight message, and writes not reported for what is missing", () => {
    const { topic: _topic, ...bare } = rover.streams[0];
    const card = { ...bare, id: "beat", mavlink_message: "HEARTBEAT", can_prove: [], rate_hz: undefined, bytes_per_s: undefined, stamp_means: "unknown" };
    render(<StreamsPane pkg={{ ...drone, streams: [card] }} />);
    expect(screen.getByText("HEARTBEAT")).toBeTruthy();
    expect(screen.getAllByText("not reported").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("nothing")).toBeTruthy();
    expect(screen.getByText("Unknown")).toBeTruthy();
  });
});

describe("StreamsPane, small and unknown", () => {
  it("does not round a small stream to zero, and warns about an unknown time stamp", () => {
    const card = { ...rover.streams[0], bytes_per_s: 400, stamp_means: "unknown" };
    render(<StreamsPane pkg={{ ...rover, streams: [card] }} />);
    expect(screen.getByText("400 B/s")).toBeTruthy();
    expect(screen.getByText("Unknown").className).toContain("text-warn");
  });
});

describe("RemotePane", () => {
  it("says what STOP does, what a button sends and what it waits for", () => {
    render(<RemotePane pkg={rover} />);
    expect(screen.getByText(rover.remote_control.stop)).toBeTruthy();
    const row = screen.getByRole("heading", { name: "Forward" }).closest("li");
    expect(row.textContent).toContain("twist.linear.x 0.1 m/s");
    expect(row.textContent).toContain("Speed goes to zero");
    expect(row.textContent).toContain(`Off until this test passes: ${label("gateway:calibration_step_kind", "drive")}`);
    expect(screen.getByText(/The wheels brake to zero\.$/)).toBeTruthy();
  });

  it("warns about a sender that nobody declared, a setting to change and a robot it may not command", () => {
    const join = {
      ...rover.join,
      may_command: false,
      other_command_sources: [{ what: "joystick", declared: false }],
      settings_to_change: ["Turn the timeout on."],
    };
    render(<RemotePane pkg={{ ...rover, join, remote_control: { stop: "It stops.", controls: [] } }} />);
    expect(screen.getByText("Hive only reads this robot. It sends no commands.")).toBeTruthy();
    expect(screen.getByText(/joystick can command it too, and nobody declared it/)).toBeTruthy();
    expect(screen.getByText(/Turn the timeout on\./)).toBeTruthy();
    expect(screen.getByText("No buttons")).toBeTruthy();
  });

  it("marks a button whose test has passed", () => {
    const [control] = rover.remote_control.controls;
    render(<RemotePane pkg={{ ...rover, remote_control: { stop: "It stops.", controls: [{ ...control, passed: true }] } }} />);
    expect(screen.getByText("Tested")).toBeTruthy();
    expect(screen.queryByText(/Off until/)).toBeNull();
  });
});
