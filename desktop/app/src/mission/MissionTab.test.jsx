// @vitest-environment jsdom
// Tests the Mission tab with the store: the example fills the box, words go out, and the parts get the state.
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { setSlices } from "../api/store.js";
import { missionPlan, missionStateAt } from "../testing/fixtures.js";
import MissionTab from "./MissionTab.jsx";

const sent = vi.hoisted(() => []);
vi.mock("../api/exec.js", () => ({
  startMission: async (words) => sent.push(["start", words]),
  sendMessage: async (words, when) => sent.push(["message", words, when]),
  answerQuestion: async () => {},
  approvePlan: async () => {},
  editPlan: async () => {},
  rejectPlan: async () => {},
}));
vi.mock("../live/LiveMission.jsx", () => ({ LiveMission: () => <p>Running card</p> }));
vi.mock("../live/RepairNotice.jsx", () => ({ RepairNotice: () => null }));
vi.mock("../live/ArenaCard.jsx", () => ({ ArenaCard: () => null }));
vi.mock("../live/RightRail.jsx", () => ({ RightRail: ({ mission }) => <aside>{`Rail of ${mission?.mission_id ?? "nothing"}`}</aside> }));
vi.mock("../live/liveModel.js", async (original) => ({ ...(await original()), answeredBy: () => "code" }));

const up = { up: true, since: 0 };
const conn = { exec: up, fleet: up, composer: up, door2: up };
const scrolled = [];

beforeEach(() => {
  Element.prototype.scrollIntoView = function scroll() {
    scrolled.push(this.id);
  };
});
afterEach(() => {
  delete Element.prototype.scrollIntoView;
  scrolled.length = 0;
  sent.length = 0;
});

const set = (slices) => act(() => setSlices(slices));
const box = () => screen.getByRole("textbox", { name: /Goal for the fleet|Message for the running mission/ });

describe("MissionTab", () => {
  it("puts the example in the box, and sends it only when the person does", async () => {
    setSlices({ conn, mission: missionStateAt(1) });
    render(<MissionTab />);
    fireEvent.click(screen.getByRole("button", { name: "Bring the red box to home base." }));
    expect(box().value).toBe("Bring the red box to home base.");
    expect(document.activeElement).toBe(box());
    expect(sent).toEqual([]);
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Send goal" })));
    expect(sent).toEqual([["start", "Bring the red box to home base."]]);
    expect(box().value).toBe("");
  });

  it("keeps the typed words while another tab is open", async () => {
    setSlices({ conn, mission: missionStateAt(1) });
    const { unmount } = render(<MissionTab />);
    fireEvent.change(box(), { target: { value: "Bring the red box" } });
    unmount();
    render(<MissionTab />);
    expect(box().value).toBe("Bring the red box");
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Send goal" })));
    cleanup();
    render(<MissionTab />);
    expect(box().value).toBe("");
  });

  it("follows the mission from the plan to the run", async () => {
    setSlices({ conn, mission: { ...missionStateAt(31), plan: missionPlan() }, plans: [missionPlan()] });
    render(<MissionTab />);
    expect(box().disabled).toBe(true);
    screen.getByText("Approve, change or reject the plan above.");
    screen.getByText("Rail of m12");
    set({ mission: { ...missionStateAt(33), plan: missionPlan() } });
    screen.getByText("Running card");
    expect(screen.queryByRole("button", { name: "Approve plan" })).toBeNull();
    fireEvent.change(box(), { target: { value: "Stop looking" } });
    await act(async () => fireEvent.click(screen.getByRole("button", { name: "Send now" })));
    expect(sent).toEqual([["message", "Stop looking", "now"]]);
  });

  it("moves the page when the state changes, not with every line of the log", () => {
    const mission = { ...missionStateAt(33), plan: missionPlan() };
    setSlices({ conn, mission, plans: [missionPlan()] });
    render(<MissionTab />);
    expect(scrolled).toEqual(["mission-now"]);
    set({ log: [{ seq: 1, at: 1, event: "stop_seen", words: "Stop seen." }] });
    screen.getByText("Stop seen.");
    expect(scrolled).toHaveLength(1);
    set({ mission: { ...mission, state: "suspended" } });
    expect(scrolled).toHaveLength(2);
  });

  it("closes the box and keeps the mission on screen when the Executive goes away", () => {
    setSlices({ conn: { ...conn, exec: { up: false, since: 5 } }, mission: { ...missionStateAt(33), plan: missionPlan() } });
    render(<MissionTab />);
    expect(box().disabled).toBe(true);
    screen.getByText("Running card");
    expect(screen.getAllByText(/The Executive does not answer\./).length).toBeGreaterThan(0);
  });
});
