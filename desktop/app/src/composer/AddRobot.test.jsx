// @vitest-environment jsdom
// Tests the form for a robot: what must be answered, the page it sends, a sent file, and refusals in place.
import { fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { setName } from "../api/session.js";
import { example } from "../testing/fixtures.js";
import { AddRobot } from "./AddRobot.jsx";

const COMMIT = "4f1c".repeat(10);
const run = example("onboarding", "onboarding_run--pick-a-setup");
let calls;
let reply;

beforeEach(() => {
  calls = [];
  reply = { status: 200, body: run };
  setName("Maya");
  vi.stubGlobal("fetch", async (path, init) => {
    const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    calls.push({ method: init.method, path: decodeURIComponent(path), body });
    if (init.method === "PUT") return { status: 200, ok: true, text: async () => "" };
    return { status: reply.status, ok: reply.status < 300, text: async () => JSON.stringify(reply.body) };
  });
});
afterEach(() => vi.unstubAllGlobals());

const box = (name) => screen.getByLabelText(name);
const type = (name, value) => fireEvent.change(box(name), { target: { value } });
const press = (name) => fireEvent.click(screen.getByRole("button", { name }));
const start = () => screen.getByRole("button", { name: "Start reading" });
const file = (n) => within(screen.getByRole("listitem", { name: `File ${n}` }));
const notProvided = () => screen.getAllByRole("checkbox", { name: / not provided$/ });

function fillRover() {
  type("Robot id", "rover-01");
  type("Repository", "https://git.example/rover");
  type("Commit", COMMIT);
  type("Path in the repository", "src");
  notProvided().forEach((mark) => fireEvent.click(mark));
}

describe("AddRobot", () => {
  it("waits until every wanted file is there or marked as not provided", () => {
    render(<AddRobot />);
    expect(start().disabled).toBe(true);
    expect(screen.getByText(/^Add these or mark them as not provided: /)).toBeTruthy();
    expect(notProvided()).toHaveLength(3);
    notProvided().forEach((mark) => fireEvent.click(mark));
    expect(start().disabled).toBe(false);
  });

  it("sends a valid intake and hands over the run", async () => {
    const onStarted = vi.fn();
    render(<AddRobot onStarted={onStarted} />);
    fillRover();
    type("Command entry", "/cmd_vel_auto");
    fireEvent.click(box("The link to the robot uses no security keys"));
    fireEvent.click(box("Nothing else can command the robot"));
    fireEvent.click(start());
    await vi.waitFor(() => expect(onStarted).toHaveBeenCalledWith(run));
    expect(calls).toHaveLength(1);
    const { path, body } = calls[0];
    expect(path).toBe("/api/composer/runs");
    checkPage(body);
    expect(body).toMatchObject({
      robot_id: "rover-01",
      inputs: [{ kind: "code", repo: "https://git.example/rover", commit: COMMIT, path: "src" }],
      not_provided: ["urdf", "param_file", "deploy_config"],
      command_entry: "/cmd_vel_auto",
      security: "none",
      other_command_sources: [],
      by: "Maya",
    });
  });

  it("sends a file from this computer first", async () => {
    const onStarted = vi.fn();
    const params = new File(["COM_OF_LOSS_T 1"], "drone.params");
    // jsdom's File cannot read its own bytes. Every browser's can.
    params.arrayBuffer = async () => new TextEncoder().encode("COM_OF_LOSS_T 1").buffer;
    render(<AddRobot onStarted={onStarted} />);
    type("Robot id", "drone-01");
    fireEvent.change(file(1).getByLabelText("What is it?"), { target: { value: "param_file" } });
    fireEvent.change(file(1).getByLabelText("Where is it?"), { target: { value: "computer" } });
    fireEvent.change(file(1).getByLabelText("File"), { target: { files: [params] } });
    fireEvent.change(box("What else can command it, one per line"), { target: { value: "radio of the safety pilot\n\n" } });
    fireEvent.click(start());
    await vi.waitFor(() => expect(onStarted).toHaveBeenCalled());
    expect(calls.map(({ method }) => method)).toEqual(["PUT", "POST"]);
    const { body } = calls[1];
    checkPage(body);
    expect(calls[0].path).toBe(`/api/composer/files/${body.inputs[0].content_hash}`);
    expect(body.other_command_sources).toEqual(["radio of the safety pilot"]);
    expect(body).not.toHaveProperty("firmware");
  });

  it("asks for the firmware only for a flight controller", () => {
    render(<AddRobot />);
    expect(screen.queryByRole("heading", { name: "Firmware" })).toBeNull();
    type("Robot id", "drone-01");
    expect(screen.getByRole("heading", { name: "Firmware" })).toBeTruthy();
    fireEvent.click(box("It is a drone with a flight controller"));
    expect(screen.queryByRole("heading", { name: "Firmware" })).toBeNull();
  });

  it("asks for the arguments of a body file, and adds and removes files", () => {
    render(<AddRobot />);
    press("Add a file");
    expect(file(2).getByLabelText("What is it?").value).toBe("urdf");
    fireEvent.change(file(2).getByLabelText("Arguments, name:=value"), { target: { value: "use_arm:=true" } });
    fireEvent.click(file(1).getByRole("button", { name: "Remove" }));
    expect(screen.queryByRole("listitem", { name: "File 2" })).toBeNull();
    expect(file(1).getByLabelText("Arguments, name:=value").value).toBe("use_arm:=true");
  });

  it("says what is wrong beside the button and sends nothing", async () => {
    render(<AddRobot />);
    fillRover();
    type("Commit", "main");
    fireEvent.click(start());
    expect((await screen.findByRole("alert")).textContent).toContain("The commit has 40 characters");
    expect(calls).toEqual([]);
  });

  it("shows the refusal of the Composer and keeps the form", async () => {
    reply = { status: 409, body: { schema: "hive.composer_refusal/v1", code: "run_open", says: "rover-01 already has an open run." } };
    const onStarted = vi.fn();
    render(<AddRobot onStarted={onStarted} />);
    fillRover();
    fireEvent.click(start());
    expect((await screen.findByRole("alert")).textContent).toContain("rover-01 already has an open run.");
    expect(box("Robot id").value).toBe("rover-01");
    expect(onStarted).not.toHaveBeenCalled();
  });

  it("fills in the id when a robot is added again, and warns about secrets", () => {
    render(<AddRobot robotId="rover-01" />);
    expect(box("Robot id").value).toBe("rover-01");
    expect(screen.getByRole("heading", { name: "Add rover-01 again" })).toBeTruthy();
    expect(screen.getByText(/Take keys and passwords out of the files/)).toBeTruthy();
  });
});
