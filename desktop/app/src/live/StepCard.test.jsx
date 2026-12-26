// @vitest-environment jsdom
// The step of a person: its title and order, Done, Can't with a reason, and no Skip.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { means, values } from "../api/words.js";
import { fleetStatus, missionPlan, missionStateAt } from "../testing/fixtures.js";
import { StepCard } from "./StepCard.jsx";

const plan = missionPlan();
const STOPPED = "The robot is stopped now. That is expected.";
const drone = (stop) => fleetStatus({ "drone-01": { stop } });
let posts;
let answer;
beforeEach(() => {
  posts = [];
  answer = { status: 200, body: missionStateAt(77) };
  setName("Sam");
  vi.stubGlobal("fetch", async (path, init) => {
    posts.push({ path, body: JSON.parse(init.body) });
    return new Response(JSON.stringify(answer.body), { status: answer.status });
  });
});
afterEach(() => vi.unstubAllGlobals());

const taskFor = (step, about = ["drone-01"]) => ({ task_id: "t2", stage: 2, kind: "person", words: "Do the step.", person: { step, about } });
const show = (step, more = {}) => render(<StepCard mission={{ state: "executing", tasks: [] }} plan={plan} task={taskFor(step)} {...more} />);
const click = (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

it.each(values("executive:person_step").map((entry) => entry.value))("%s has its title and its words, and no Skip", (step) => {
  show(step, { fleet: drone("confirmed") });
  expect(screen.getByText(means("executive:person_step", step))).toBeTruthy();
  expect(screen.getByText("Do the step.")).toBeTruthy();
  expect(screen.getByText("About: drone-01")).toBeTruthy();
  expect(screen.queryByRole("button", { name: /skip/i })).toBeNull();
  const rearms = ["place_robot", "swap_battery"].includes(step);
  expect(Boolean(screen.queryByText(STOPPED))).toBe(rearms);
  if (rearms) {
    expect(screen.getAllByRole("listitem").slice(-3).map((item) => item.textContent)[1]).toBe("Press Done.");
    expect(screen.getByRole("link", { name: "Open drone-01" }).getAttribute("href")).toContain("drone-01");
  }
});

it("calls the robot stopped only while it is: not before its battery is out, and not after the re-arm", () => {
  const card = (fleet) => <StepCard fleet={fleet} mission={{ tasks: [] }} plan={plan} task={taskFor("swap_battery")} />;
  const { rerender } = render(card(drone("none")));
  expect(screen.queryByText(STOPPED)).toBeNull();
  expect(screen.getByText("Press Done.")).toBeTruthy();
  for (const stop of ["stopping", "confirmed", "not_held"]) {
    rerender(card(drone(stop)));
    expect(screen.getByText(STOPPED)).toBeTruthy();
  }
  for (const fleet of [drone("none"), drone("unknown"), fleetStatus({ "rover-01": { stop: "confirmed" }, "drone-01": { stop: "none" } }), null]) {
    rerender(card(fleet));
    expect(screen.queryByText(STOPPED)).toBeNull();
  }
});

it("says that Hive checks after Done, and Done can be pressed again", async () => {
  vi.useFakeTimers({ toFake: ["Date"], now: new Date(2027, 3, 1, 14, 3, 20) });
  show("swap_battery");
  await click("Done");
  expect(screen.getByRole("status").textContent).toBe("Done at 14:03. Hive checks it now.");
  await click("Done");
  expect(posts.map((post) => post.path)).toEqual(["/api/exec/mission/steps/t2/done", "/api/exec/mission/steps/t2/done"]);
  expect(posts[0].body.act_id).not.toBe(posts[1].body.act_id);
});

it("still says so after the way to the Fleet tab and back, from the log, until the step is shown again", () => {
  const at = new Date(2027, 3, 1, 14, 3, 20).getTime() / 1000;
  const row = (more) => ({ event: "person_step", task_id: "t2", at, ...more });
  const log = [row({ at: at - 60 }), row({ operator_name: "Sam" }), row({ task_id: "t9", at: at + 1 })];
  const { unmount } = show("swap_battery", { log });
  expect(screen.getByRole("status").textContent).toBe("Done at 14:03. Hive checks it now.");
  unmount();
  show("swap_battery", { log: [...log, row({ at: at + 60 })] });
  expect(screen.queryByRole("status")).toBeNull();
});

it("forgets its own click when the step is shown again", async () => {
  const { rerender } = show("swap_battery");
  await click("Done");
  expect(screen.getByRole("status")).toBeTruthy();
  const log = [{ event: "person_step", task_id: "t2", at: Date.now() / 1000 + 60 }];
  rerender(<StepCard log={log} mission={{ state: "executing", tasks: [] }} plan={plan} task={taskFor("swap_battery")} />);
  expect(screen.queryByRole("status")).toBeNull();
});

it("does not say that Hive checks once the step was not proved, and says it again after the next Done", async () => {
  const at = new Date(2027, 3, 1, 14, 3, 20).getTime() / 1000;
  vi.useFakeTimers({ toFake: ["Date"], now: (at + 120) * 1000 });
  const done = { event: "person_step", task_id: "t2", at, operator_name: "Sam" };
  const refused = { event: "recovery", task_id: "t2", at: at + 60, words: "The step is not proved. Press Done again when it is right." };
  const ask = { reason: "PRECONDITION_MISSING", task_id: "t2", words: refused.words };
  const card = (state, log, more) => <StepCard log={log} mission={{ state, tasks: [], ...more }} plan={plan} task={taskFor("swap_battery")} />;
  const { rerender } = render(card("executing", [done]));
  expect(screen.getByRole("status")).toBeTruthy();
  rerender(card("recovering", [done], { ask })); // the state can come before the row
  expect(screen.queryByRole("status")).toBeNull();
  rerender(card("executing", [done, refused])); // and the row before the state
  expect(screen.queryByRole("status")).toBeNull();
  rerender(card("recovering", [done, refused], { ask }));
  expect(screen.queryByRole("status")).toBeNull();
  await click("Done");
  expect(posts).toHaveLength(1);
  rerender(card("executing", [done, refused]));
  expect(screen.getByRole("status").textContent).toBe("Done at 14:05. Hive checks it now.");
});

it("does not say done when the Executive refuses", async () => {
  answer = { status: 409, body: { schema: "hive.exec_refusal/v1", refusal: "wrong_state", words: "This step is not open." } };
  show("place_robot");
  await click("Done");
  expect(screen.getByRole("alert").textContent).toContain("This step is not open.");
  expect(screen.queryByRole("status")).toBeNull();
});

it("sends Can't only with what stopped the person", async () => {
  show("place_robot");
  await click("Can't");
  expect(screen.getByRole("button", { name: "Send" }).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("What stopped you?"), { target: { value: "The battery is missing." } });
  await click("Send");
  expect(posts[0].path).toMatch(/steps\/t2\/cannot$/);
  expect(posts[0].body.words).toBe("The battery is missing.");
});

it("lists the floor rules that are not proved when the layout has to be fixed", () => {
  const rules = [
    { rule: "box_apart", verdict: "failed", words: "obj-0003 and obj-0004 stand 0.4 m apart." },
    { rule: "box_count", verdict: "proved", words: "Six boxes." },
    { rule: values("executive:arena_rule")[0].value, verdict: "unproven" },
  ];
  show("fix_layout", { mission: { tasks: [], arena: { rules } } });
  expect(screen.getByText("obj-0003 and obj-0004 stand 0.4 m apart.")).toBeTruthy();
  expect(screen.getByText(values("executive:arena_rule")[0].means)).toBeTruthy();
  expect(screen.queryByText("Six boxes.")).toBeNull();
});

it("closes its buttons while the Executive is down", () => {
  show("clear_arena", { disabled: true });
  expect(screen.getByRole("button", { name: "Done" }).disabled).toBe(true);
  expect(screen.getByRole("button", { name: "Can't" }).disabled).toBe(true);
});
