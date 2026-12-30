// @vitest-environment jsdom
// A question of a robot: every kind, the answers it allows, and what the Executive gets.
import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { setName } from "../api/session.js";
import { values } from "../api/words.js";
import { missionStateAt } from "../testing/fixtures.js";
import { HandUpCard } from "./HandUpCard.jsx";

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

const base = {
  kind: "unsure",
  question: "which_object",
  words: "Two boxes fit.",
  about: ["obj-0003", "obj-0007"],
  tried: [{ approach: "Look from the left", reason: "OBJECT_NOT_FOUND", observation_ids: ["o1"] }, { approach: "Look from above", reason: "TIMEOUT" }],
  known: ["One box is red."],
  missing: ["Which box is nearer."],
  irreversible_next: true,
  suggestion: "Send the drone.",
};
const show = (hand_up = {}, more = {}) =>
  render(<HandUpCard item={{ attempt_id: "m12.r1.t12.a1", robot_id: "rover-01", hand_up: { ...base, ...hand_up } }} missionId="m12" now={100} {...more} />);
const click = (name) => act(async () => fireEvent.click(screen.getByRole("button", { name })));

it("shows what the robot tried, knows, misses and suggests, and that the next step is final", () => {
  show({}, { since: 58 });
  for (const words of ["rover-01 asks", "Two boxes fit.", "About: obj-0003, obj-0007", "One box is red.", "Which box is nearer."]) {
    expect(screen.getByText(words)).toBeTruthy();
  }
  expect(screen.getByText("It suggests: Send the drone.")).toBeTruthy();
  expect(screen.getByText("The next step cannot be undone.")).toBeTruthy();
  expect(screen.getByText("It has waited for 42 s.")).toBeTruthy();
  expect(screen.getByText(/Look from the left/).closest("li").textContent).toContain("object not found");
});

it("leaves out what the robot did not send", () => {
  show({ question: undefined, about: undefined, tried: [], known: undefined, missing: [], irreversible_next: false, suggestion: undefined });
  for (const words of [/What it tried/, /What it knows/, /could not tell/, /suggests/, /undone/, /has waited/, /About/]) {
    expect(screen.queryByText(words)).toBeNull();
  }
});

it("opens the pictures of one try", async () => {
  show();
  await click("Pictures of: Look from the left");
  expect(screen.getByRole("img").getAttribute("src")).toBe("/api/exec/missions/m12/frames/o1");
});

it("sends the missing fact only when there is one", async () => {
  show();
  expect(screen.getByRole("button", { name: "Send the fact" }).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Tell it the missing fact"), { target: { value: "  The left one. " } });
  await click("Send the fact");
  expect(posts).toHaveLength(1);
  expect(posts[0].body).toMatchObject({ kind: "clarify", words: "The left one.", operator_name: "Sam" });
});

it("sends one to three extra tries", async () => {
  show({ kind: "retriable" });
  const options = [...screen.getByLabelText("Extra tries").options].map((option) => option.value);
  expect(options).toEqual(["1", "2", "3"]);
  await click("Try again");
  fireEvent.change(screen.getByLabelText("Extra tries"), { target: { value: "3" } });
  await click("Try again");
  expect(posts.map((post) => [post.body.kind, post.body.extra_tries])).toEqual([
    ["retry", 1],
    ["retry", 3],
  ]);
});

it.each(["retriable", "unsure"])("can give up when it is %s", async (kind) => {
  show({ kind });
  await click("Give up");
  expect(posts[0].body.kind).toBe("give_up");
});

it("takes no answer while it waits for the deck, and shows who holds it", () => {
  const mission = { grants: [{ resource: "mule_deck", robot_id: "drone-01", holder: "x" }], tasks: [] };
  show({ kind: "awaiting_grant" }, { mission });
  expect(screen.getByText("Hive answers this one: it waits for the deck.")).toBeTruthy();
  expect(screen.getByText(/drone-01 holds the deck/)).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Give up" })).toBeNull();
});

it("takes no answer after it gave up", () => {
  show({ kind: "failed" });
  expect(screen.getByText("It gave up. The Executive decides what is next.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Give up" })).toBeNull();
});

it("covers every kind of the list", () => {
  expect(values("executive:hand_up_kind").map((entry) => entry.value).sort()).toEqual(["awaiting_grant", "failed", "retriable", "unsure"]);
});

it("shows a refusal in the card and keeps the words", async () => {
  answer = { status: 409, body: { schema: "hive.exec_refusal/v1", refusal: "wrong_state", words: "The robot does not ask anymore." } };
  show();
  fireEvent.change(screen.getByLabelText("Tell it the missing fact"), { target: { value: "Left." } });
  await click("Send the fact");
  expect(screen.getByRole("alert").textContent).toContain("The robot does not ask anymore.");
  expect(screen.getByLabelText("Tell it the missing fact").value).toBe("Left.");
});

it("closes its buttons while the Executive is down", () => {
  show({ kind: "retriable" }, { disabled: true });
  expect(screen.getByRole("button", { name: "Try again" }).disabled).toBe(true);
  expect(screen.getByRole("button", { name: "Give up" }).disabled).toBe(true);
});
