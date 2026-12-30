// Tests how the form becomes an intake: the checks, the files that are sent, and the page against its schema.
import { beforeEach, describe, expect, it, vi } from "vitest";
import { checkPage } from "../../dev/pages.mjs";
import { example } from "../testing/fixtures.js";
import { buildIntake, requiredKinds, unansweredKinds } from "./intake.js";

const COMMIT = "4f1c".repeat(10);
const repo = "https://git.example/rover";
const page = (intake) => ({ ...intake, schema: "hive.intake/v1", by: "Maya" });
let sent;

beforeEach(() => {
  sent = [];
  vi.stubGlobal("fetch", async (path, init) => {
    sent.push({ path: decodeURIComponent(path), method: init.method });
    return { status: 200, ok: true, text: async () => "" };
  });
  return () => vi.unstubAllGlobals();
});

const rover = (change) => ({
  robotId: "rover-01",
  repo,
  commit: COMMIT,
  files: [
    { kind: "code", path: "src" },
    { kind: "urdf", path: "src/rover.urdf.xacro", xacroArgs: ["use_arm:=true", " "] },
    { kind: "param_file", path: "config/base.yaml", xacroArgs: ["ignored:=1"] },
  ],
  notProvided: ["deploy_config"],
  commandEntry: "/cmd_vel_auto",
  otherSources: [],
  mac: "2C-CF-67-0A-11-01",
  security: "none",
  ...change,
});

describe("buildIntake", () => {
  it("makes the same page as the shared example", async () => {
    const shared = example("onboarding", "intake--rover");
    const intake = page(await buildIntake(rover()));
    checkPage(intake);
    expect(intake.command_entry).toBe(shared.command_entry);
    expect(intake.mac).toBe(shared.mac);
    expect(intake.other_command_sources).toEqual([]);
    expect(intake.inputs[1].xacro_args).toEqual(["use_arm:=true"]);
    expect(intake.inputs[2]).toEqual({ kind: "param_file", repo, commit: COMMIT, path: "config/base.yaml" });
    expect(sent).toEqual([]);
  });

  it("sends a file from this computer and names it by its hash", async () => {
    const file = new File(["a: 1\n"], "base.yaml");
    const intake = page(await buildIntake(rover({ repo: "", commit: "", files: [{ kind: "param_file", file }] })));
    const [input] = intake.inputs;
    expect(input).toMatchObject({ kind: "param_file", path: "base.yaml" });
    expect(input.content_hash).toMatch(/^sha256:[0-9a-f]{64}$/);
    expect(sent).toEqual([{ method: "PUT", path: `/api/composer/files/${input.content_hash}` }]);
    checkPage(intake);
  });

  it("leaves out what nobody answered", async () => {
    const intake = await buildIntake(rover({ commandEntry: " ", otherSources: undefined, mac: "", security: undefined }));
    for (const name of ["command_entry", "other_command_sources", "mac", "security", "firmware"]) expect(intake).not.toHaveProperty(name);
    checkPage(page(intake));
  });

  it("does not call a file missing that is there", async () => {
    const intake = await buildIntake(rover({ notProvided: ["code", "deploy_config"] }));
    expect(intake.not_provided).toEqual(["deploy_config"]);
  });

  it("takes the whole firmware or none of it", async () => {
    const drone = (firmware) => buildIntake(rover({ robotId: "drone-01", firmware }));
    const whole = { autopilot: "px4", version: "v1.18.0", build_target: "holybro_kakuteh7", airframe: "4601" };
    const intake = await drone(whole);
    expect(intake.firmware).toEqual(whole);
    checkPage(page(intake));
    expect(await drone({ autopilot: "px4", version: "", build_target: "", airframe: "" })).not.toHaveProperty("firmware");
    await expect(drone({ ...whole, airframe: "" })).rejects.toThrow("The firmware needs the airframe too.");
  });

  it("refuses bad fields before any file leaves", async () => {
    const file = new File(["x"], "a.yaml");
    const wrong = [
      [{ robotId: "Rover 1" }, "The robot id has small letters"],
      [{ files: [] }, "Add at least one file."],
      [{ files: [{ kind: "param_file", file }, { kind: "code", path: "" }] }, "Choose a file or type a path"],
      [{ repo: "" }, "Type the address of the repository."],
      [{ commit: "main" }, "The commit has 40 characters"],
      [{ mac: "12:34" }, "The Wi-Fi address has six pairs"],
    ];
    for (const [change, words] of wrong) await expect(buildIntake(rover(change))).rejects.toThrow(words);
    expect(sent).toEqual([]);
  });
});

describe("what Hive wants of a robot", () => {
  it("asks a drone for its parameters and the others for code, body and settings", () => {
    expect(requiredKinds(true)).toEqual(["param_file"]);
    expect(requiredKinds(false)).toEqual(["code", "urdf", "param_file", "deploy_config"]);
  });

  it("names what is neither there nor marked", () => {
    const left = unansweredKinds({ files: [{ kind: "code" }], notProvided: ["deploy_config"], hasFirmware: false });
    expect(left).toEqual(["urdf", "param_file"]);
  });
});
