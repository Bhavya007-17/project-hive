// Tests the words and looks of the shared world on the real messages of the sample mission.
import { describe, expect, it } from "vitest";
import { values } from "../api/words.js";
import { applyChange, applyObservation, emptyWorld } from "../api/worldState.js";
import { missionLines } from "../testing/fixtures.js";
import { clock } from "../ui/text.js";
import { factRows, isEmptyWorld, lastSeen, mapLabel, sourceWords, statusLook, thingPlace, thingState, thingWords } from "./worldText.js";

/* The world as the app knows it after line n of the mission. */
function worldAt(n) {
  let world = emptyWorld;
  for (const line of missionLines()) {
    if (line.n > n) break;
    if (line.schema === "hive.observation/v1") world = applyObservation(world, line.body);
    if (line.carrier === "/hive/world/changes") world = applyChange(world, line.body);
  }
  return world;
}

const fact = (value, more = {}) => ({
  value, state: "observed", observer: "rover-01", stream: "lidar", filter: "box_groups", capturedAt: 100, seenBy: ["rover-01"], ...more,
});
const thing = (facts, relations = {}) => ({ name: "box_17", facts, relations });

describe("statusLook", () => {
  it("knows every belief state, each with its own look", () => {
    const looks = values("perception:belief_state").map(({ value }) => statusLook(value));
    expect(new Set(looks.map((look) => `${look.stroke} ${look.dash}`)).size).toBe(looks.length);
    expect(looks.every((look) => look.word && look.tone)).toBe(true);
  });

  it("never calls a predicted or an unreported state seen", () => {
    expect(statusLook("predicted")).toMatchObject({ word: "Predicted, not seen", stroke: "predicted", dash: [6, 4] });
    expect(statusLook(null)).toMatchObject({ word: "State not reported", stroke: "faint", dash: [2, 3] });
    expect(statusLook("observed")).toMatchObject({ word: "Observed", tone: "live", dash: [] });
    expect(statusLook("contested").tone).toBe("warn");
  });

  it("marks a state of a later version as one to look at", () => {
    expect(statusLook("dreamed")).toMatchObject({ word: "Dreamed", tone: "warn" });
  });
});

describe("words of a thing", () => {
  it("follows the red box through the mission", () => {
    expect(thingWords(worldAt(241).objects.box_17)).toBe("red box, held by the gripper of rover-01");
    expect(thingWords(worldAt(277).objects.box_17)).toBe("red box, on the deck of mule-01");
    expect(thingWords(worldAt(301).objects.box_17)).toBe("red box, on the deck of mule-01");
  });

  it("keeps the gripper when the empty floor comes from the same moment", () => {
    expect(thingWords(worldAt(242).objects.box_17)).toBe("red box, held by the gripper of rover-01");
  });

  it("says where a thing is, that it is gone, or that nobody said", () => {
    const pose = { x_m: 2.9, y_m: 1.1 };
    expect(thingWords(thing({ class: fact("box"), pose: fact(pose) }))).toBe("box, at x 2.9 m, y 1.1 m");
    expect(thingWords(thing({ pose: fact(pose), presence: fact("not_at_last_location", { capturedAt: 200 }) }))).toBe("not at its last place");
    expect(thingWords(thing({ color: fact("red") }))).toBe("red, place not reported");
    expect(thingWords(thing({ pose: fact(pose, { capturedAt: 300 }) }, { "on:mule-01/deck": fact("mule-01/deck") }))).toBe("at x 2.9 m, y 1.1 m");
  });

  it("writes the words of the lists, not their codes", () => {
    expect(thingWords(thing({ color: fact("not_red"), class: fact("box") }))).toBe("not red box, place not reported");
    const rows = factRows(thing({ color: fact("not_red"), class: fact("landing_pad") }));
    expect(rows.map((row) => row.value)).toEqual(["not red", "landing pad"]);
  });

  it("never calls a thing gone that was seen at its last place", () => {
    const there = thing({ pose: fact({ x_m: 1, y_m: 2 }), presence: fact("present", { capturedAt: 200 }) });
    expect(thingWords(there)).toBe("at x 1 m, y 2 m");
    expect(factRows(there).at(-1)).toMatchObject({ name: "Presence", value: "Present" });
  });

  it("takes the state of the place, but a conflict anywhere comes first", () => {
    expect(thingState(worldAt(277).objects.box_17)).toBe("predicted");
    const pose = fact({ x_m: 1, y_m: 1 }, { state: "stale" });
    expect(thingState(thing({ pose, class: fact("box", { capturedAt: 200 }) }))).toBe("stale");
    expect(thingState(thing({ pose, color: fact("red", { state: "contested" }) }))).toBe("contested");
    expect(thingState(thing({ color: fact("red", { state: "stale", capturedAt: 1 }), class: fact("box") }))).toBe("observed");
    expect(thingState(thing({}))).toBeNull();
    expect(thingPlace(thing({}))).toBeNull();
  });

  it("names the newest sighting, never a declared fact", () => {
    const both = thing({ class: fact("box"), color: fact("red", { capturedAt: 150, seenBy: ["drone-01", "rover-01"] }) });
    expect(lastSeen(both)).toEqual({ by: "drone-01, rover-01", at: 150, predicted: false });
    const carried = thing({ class: fact("box"), pose: fact({ x_m: 0, y_m: 0 }, { state: "predicted", capturedAt: 160 }) });
    expect(lastSeen(carried)).toEqual({ by: "rover-01", at: 160, predicted: true });
    expect(lastSeen(thing({ pose: fact({ x_m: 0, y_m: 0 }, { state: "declared" }) }))).toBeNull();
  });
});

describe("rows of the card", () => {
  it("gives a value for each fact, in the order of the shared page, relations last", () => {
    const rows = factRows(
      thing(
        {
          pose: fact({ x_m: 2.9, y_m: 1.1, z_m: 0.064, yaw_rad: Math.PI / 2, sigma_x_m: 0.02, sigma_y_m: 0.03 }),
          size: fact({ length_m: 0.128, width_m: 0.126, height_m: 0.127 }),
          color: fact("red"),
          presence: fact("not_at_last_location"),
        },
        { "on:mule-01/deck": fact("mule-01/deck") },
      ),
    );
    expect(rows.map(({ name, value }) => [name, value])).toEqual([
      ["Color", "red"],
      ["Size", "0.128 × 0.126 × 0.127 m"],
      ["Pose", "x 2.9 m, y 1.1 m, z 0.06 m, heading 90.0°, error 0.03 m"],
      ["Presence", "Not at last location"],
      ["On", "mule-01/deck"],
    ]);
  });

  it("says when the heading or the error is not reported", () => {
    const [row] = factRows(thing({ pose: fact({ x_m: 1, y_m: 2 }) }));
    expect(row.value).toBe("x 1 m, y 2 m, heading not reported, error not reported");
  });

  it("tells who saw it, and never that a predicted or declared fact was seen", () => {
    expect(sourceWords(fact("box"))).toBe(`seen by rover-01, stream lidar, filter box_groups, ${clock(100)}`);
    expect(sourceWords(fact("box", { state: "predicted", stream: null, filter: null }))).toBe(
      `worked out from what was seen by rover-01, ${clock(100)}`,
    );
    expect(sourceWords(fact("x", { state: "declared" }))).toBe("true by definition, seen by nobody");
    expect(sourceWords(fact("x", { seenBy: [], observer: null, stream: null, filter: null, capturedAt: null }))).toBe(
      "observer not reported, time not reported",
    );
  });
});

it("counts robots and objects without robot parts", () => {
  const world = { ...emptyWorld, robots: { "rover-01": {} }, objects: { box_17: {}, box_18: {}, "mule-01/deck": {} } };
  expect(mapLabel(world)).toBe("Map with 1 robot and 2 objects");
  expect(isEmptyWorld(world)).toBe(false);
  expect(isEmptyWorld(emptyWorld)).toBe(true);
});
