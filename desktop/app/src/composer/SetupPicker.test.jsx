// @vitest-environment jsdom
// Tests the choice of the set-up: the command it sends, and a refusal in place.
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { example } from "../testing/fixtures.js";
import { SetupPicker } from "./SetupPicker.jsx";

const run = example("onboarding", "onboarding_run--pick-a-setup");
let calls;
let reply;

beforeEach(() => {
  calls = [];
  reply = { status: 200, body: { ...run, state: "reading" } };
  setName("Maya");
  vi.stubGlobal("fetch", async (path, init) => {
    calls.push({ path, body: JSON.parse(init.body) });
    return { status: reply.status, ok: reply.status < 300, text: async () => JSON.stringify(reply.body) };
  });
});
afterEach(() => vi.unstubAllGlobals());

describe("SetupPicker", () => {
  it("sends the picked set-up", async () => {
    render(<SetupPicker run={run} />);
    fireEvent.click(screen.getByRole("button", { name: "bringup.launch.py use_arm:=true" }));
    await vi.waitFor(() => expect(calls).toHaveLength(1));
    expect(calls[0].path).toBe("/api/composer/runs/c7/commands");
    expect(calls[0].body).toMatchObject({ command: "pick_setup", setup_id: "with_arm", by: "Maya" });
    checkPage(calls[0].body);
  });

  it("shows a refusal below the choices", async () => {
    reply = { status: 409, body: { ...example("onboarding", "composer_refusal--stale"), code: "wrong_state", says: "The run is past this step." } };
    render(<SetupPicker run={run} />);
    fireEvent.click(screen.getByRole("button", { name: "bringup.launch.py use_arm:=false" }));
    expect((await screen.findByRole("alert")).textContent).toContain("The run is past this step.");
    expect(screen.getByRole("button", { name: "bringup.launch.py use_arm:=true" }).disabled).toBe(false);
  });
});
