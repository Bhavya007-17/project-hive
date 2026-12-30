// Tests that the page checker accepts every good shared example, refuses every bad one, and names the failing part.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { checkPage, exampleSchemaId, schemas } from "./pages.mjs";

const contracts = fileURLToPath(new URL("../../../contracts/", import.meta.url));
const OWNERS = ["package", "onboarding", "perception", "executive", "gateway"];

function files(owner, sub) {
  const dir = path.join(contracts, owner, sub);
  return fs.existsSync(dir) ? fs.readdirSync(dir).filter((f) => f.endsWith(".json")) : [];
}
const read = (owner, sub, file) => JSON.parse(fs.readFileSync(path.join(contracts, owner, sub, file), "utf8"));

describe("checkPage", () => {
  it("loads the schemas of the five folders", () => {
    expect(schemas.has("hive.goal/v1")).toBe(true);
    expect(schemas.has("hive.fleet_status/v1")).toBe(true);
    expect(schemas.size).toBeGreaterThan(60);
  });

  for (const owner of OWNERS) {
    it(`accepts every good example of ${owner}`, () => {
      const names = files(owner, "examples");
      expect(names.length).toBeGreaterThan(0);
      for (const file of names) {
        expect(() => checkPage(read(owner, "examples", file), exampleSchemaId(owner, file)), `${owner}/${file}`).not.toThrow();
      }
    });

    it(`refuses every bad example of ${owner}`, () => {
      for (const file of files(owner, "examples/bad")) {
        expect(() => checkPage(read(owner, "examples/bad", file), exampleSchemaId(owner, file)), `${owner}/${file}`).toThrow();
      }
    });
  }

  it("reads the page name from the message itself", () => {
    const body = read("gateway", "examples", "fleet_status--rover.json");
    expect(checkPage(body)).toBe(body);
  });

  it("names the page and the field in the error", () => {
    const body = { ...read("gateway", "examples", "fleet_status--rover.json"), extra: 1 };
    expect(() => checkPage(body)).toThrow(/hive\.fleet_status\/v1.*extra/);
  });

  it("refuses a value that is not in a closed list", () => {
    const body = read("gateway", "examples", "fleet_status--rover.json");
    body.robots[0].link.value = "not-a-link-state";
    expect(() => checkPage(body)).toThrow(/is not in the list gateway:link_state/);
  });

  it("throws for a page that does not exist", () => {
    expect(() => checkPage({ schema: "hive.nothing/v1" })).toThrow(/no shared page "hive.nothing\/v1"/);
    expect(() => checkPage({})).toThrow(/no shared page/);
  });
});

describe("exampleSchemaId", () => {
  it("turns a file name into a page name", () => {
    expect(exampleSchemaId("onboarding", "review_bundle--rover.json")).toBe("hive.review_bundle/v1");
    expect(exampleSchemaId("gateway", "gateway_answer--refused.json")).toBe("hive.gateway_answer/v1");
  });

  it("throws when no page matches", () => {
    expect(() => exampleSchemaId("gateway", "nothing--here.json")).toThrow(/no shared page/);
  });
});
