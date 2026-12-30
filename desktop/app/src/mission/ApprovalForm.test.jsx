// @vitest-environment jsdom
// Tests the decision on a plan: the watcher's name, the dial, a change, a rejection and the refusals.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { RequestError } from "../api/request.js";
import { missionPlan } from "../testing/fixtures.js";
import { ApprovalForm } from "./ApprovalForm.jsx";

const refuse = (code, words) => async () => {
  throw new RequestError({ kind: "refused", status: 409, service: "exec", code, words });
};

function setup(props = {}) {
  const sent = [];
  render(
    <ApprovalForm
      mission={{ mission_id: "m12", state: "awaiting_approval", budgets_left: [] }}
      onApprove={async (choice) => sent.push(["approve", choice])}
      onEdit={async (words) => sent.push(["edit", words])}
      onReject={async (words) => sent.push(["reject", words])}
      plan={missionPlan()}
      {...props}
    />,
  );
  return sent;
}
const button = (name) => screen.getByRole("button", { name });
const press = async (name) => act(async () => fireEvent.click(button(name)));
const nameWatcher = (value = " Ana ") =>
  fireEvent.change(screen.getByRole("textbox", { name: "Who stands at the physical stop?" }), { target: { value } });

describe("ApprovalForm", () => {
  it("needs the name of the person at the physical stop", async () => {
    const sent = setup();
    expect(button("Approve plan").disabled).toBe(true);
    screen.getByText("Name the person at the physical stop first.");
    nameWatcher("   ");
    expect(button("Approve plan").disabled).toBe(true);
    nameWatcher();
    await press("Approve plan");
    expect(sent).toHaveLength(1);
    expect(sent[0][1].watcherName).toBe("Ana");
    expect([...sent[0][1].allow].sort()).toEqual(["extra_look", "next_stage", "reorder"]);
  });

  it("sends the dial as the operator set it", async () => {
    const sent = setup();
    nameWatcher();
    const off = screen.getAllByRole("switch").filter((one) => one.getAttribute("aria-checked") === "false");
    fireEvent.click(off[0]);
    await press("Approve plan");
    expect(sent[0][1].allow).toContain("repeat_after_look");
  });

  it("takes the buttons away after the decision", async () => {
    setup();
    nameWatcher();
    await press("Approve plan");
    expect(screen.queryByRole("button")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("Your decision is sent.");
  });

  it("sends a change with words only", async () => {
    const sent = setup();
    await press("Change plan");
    expect(button("Send change").disabled).toBe(true);
    fireEvent.change(screen.getByRole("textbox"), { target: { value: "Use the mule first" } });
    await press("Send change");
    expect(sent).toEqual([["edit", "Use the mule first"]]);
  });

  it("asks once more before a rejection and says that the first one ends the mission", async () => {
    const sent = setup();
    await press("Reject plan");
    expect(sent).toEqual([]);
    screen.getByText("This ends the mission.");
    await press("Reject plan");
    expect(sent).toEqual([["reject", undefined]]);
  });

  it("says that the work waits after a changed plan is rejected", async () => {
    setup({ ends: false });
    await press("Reject plan");
    screen.getByText("The work waits until you write a message.");
    expect(screen.queryByText("This ends the mission.")).toBeNull();
    await press("Back");
    button("Approve plan");
  });

  it("loses its buttons when the plan has changed", async () => {
    setup({ onApprove: refuse("plan_changed", "The plan has changed.") });
    nameWatcher();
    await press("Approve plan");
    expect(screen.getByRole("alert").textContent).toContain("The plan has changed.");
    screen.getByText("The new plan comes as a new card.");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it.each(["robot_not_ready", "person_on_floor", "drone_in_air", "calibration_running", "wrong_state"])(
    "keeps the buttons and the name after %s",
    async (code) => {
      setup({ onApprove: refuse(code, `Refused: ${code}`) });
      nameWatcher("Ana");
      await press("Approve plan");
      expect(screen.getByRole("alert").textContent).toContain(`Refused: ${code}`);
      expect(button("Approve plan").disabled).toBe(false);
      expect(screen.getByRole("textbox").value).toBe("Ana");
    },
  );

  it("shows the hover time only when it is known", () => {
    setup();
    expect(screen.queryByText(/hover/)).toBeNull();
    setup({ hoverLeft: 83.6 });
    screen.getByText("The drone can hover for 84 s more. Then it flies back and lands.");
  });

  it("is off while the Executive does not answer", () => {
    setup({ disabled: true });
    for (const one of screen.getAllByRole("button")) expect(one.disabled).toBe(true);
  });
});
