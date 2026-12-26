// Tests the picture of the world: where each message goes, which one is newer, and what a belief adds.
import { describe, expect, it } from "vitest";
import { example, missionLines } from "../testing/fixtures.js";
import { getStore } from "./store.js";
import { applyChange, applyObservation, emptyWorld } from "./worldState.js";

const fromMission = (id) => missionLines().find((line) => line.body?.observation_id === id).body;
const allObservations = () => missionLines().filter((line) => line.schema === "hive.observation/v1").map((line) => line.body);
const allChanges = () => missionLines().filter((line) => line.schema?.endsWith("/Change")).map((line) => line.body);
const see = (world, ...observations) => observations.reduce(applyObservation, world);

const red = fromMission("o511");
const onDeck = fromMission("o744");

const change = (fields, belief) => ({ seq: 1, kind: "updated", thing: "belief", name: "box_17", stored_at: 1798114153, belief, ...fields });
const belief = (fields) => ({
  subject: "box_17",
  property: "",
  relation: "",
  value: "",
  state: "observed",
  confidence: 0.9,
  captured_at: red.captured_at,
  age_s: 0,
  seen_by: ["drone-01"],
  observation_ids: ["o511"],
  derived_by: "newest@1",
  ...fields,
});

it("starts like the slice of the store", () => {
  expect(emptyWorld).toEqual(getStore().world);
});

describe("applyObservation", () => {
  it("puts an attribute with its place on an object", () => {
    const world = see(emptyWorld, red);
    expect(world.session).toBe("m12.s1");
    expect(world.objects.box_17.facts.color).toEqual({
      value: "red",
      state: null,
      observer: "drone-01",
      stream: "color",
      filter: "red_patch",
      score: red.score,
      capturedAt: red.captured_at,
      storedAt: red.stored_at,
      observationId: "o511",
      seenBy: ["drone-01"],
      hasPicture: true,
    });
    expect(world.objects.box_17.facts.pose.value).toEqual(red.pose);
  });

  it("puts the place of a robot with the robots, whoever saw it", () => {
    const world = see(emptyWorld, fromMission("o514"), fromMission("o527"));
    expect(Object.keys(world.robots)).toEqual(["mule-01"]);
    expect(world.robots["mule-01"].facts.pose).toMatchObject({ observer: "rover-01", observationId: "o527", hasPicture: false });
    expect(world.objects).toEqual({});
  });

  it("keeps a sighting without a name apart, with place and size only", () => {
    const world = see(emptyWorld, example("perception", "observation--box_group_from_rover"));
    const thing = world.sightings["box_groups:4"];
    expect(Object.keys(thing.facts)).toEqual(["pose", "size"]);
    expect(thing.facts.pose.observationId).toBeNull();
    expect(world.objects).toEqual({});
  });

  it("removes the sighting once its track has a name", () => {
    const named = fromMission("o620");
    const world = see(emptyWorld, fromMission("o328"), named);
    expect(named.track).toBe("box_groups:6");
    expect(world.sightings).toEqual({});
    expect(world.objects.box_17.facts.size.value).toEqual(named.size);
    expect(world.objects.box_17.facts.class.value).toBe("box");
  });

  it("keeps the color that one robot saw when another sees the box later", () => {
    const { facts } = see(emptyWorld, red, fromMission("o620")).objects.box_17;
    expect(facts.color).toMatchObject({ value: "red", observer: "drone-01" });
    expect(facts.pose).toMatchObject({ observer: "rover-01" });
  });

  it("keeps a relation with the other thing in its name", () => {
    const world = see(emptyWorld, onDeck);
    expect(world.objects.box_17.relations["on:mule-01/deck"]).toMatchObject({ value: "mule-01/deck", observationId: "o744" });
  });

  it("does not let older data replace newer data", () => {
    const newer = see(emptyWorld, fromMission("o527"));
    expect(see(newer, fromMission("o514"))).toBe(newer);
  });

  it("changes nothing when the same observation comes twice", () => {
    const world = see(emptyWorld, red, onDeck);
    expect(see(world, red, onDeck)).toBe(world);
  });

  it("ignores an observation about nothing", () => {
    expect(applyObservation(emptyWorld, { ...red, subject: undefined, track: undefined })).toBe(emptyWorld);
  });

  describe("absence", () => {
    const gone = fromMission("o733");

    it("marks a thing as not at its last place, until it is seen again", () => {
      const world = see(emptyWorld, red, gone);
      expect(world.objects.box_17.facts.presence).toMatchObject({ value: "not_at_last_location", observationId: "o733" });
      expect(world.objects.box_17.facts.pose).toBeDefined();
      expect(see(world, fromMission("o857")).objects.box_17.facts).not.toHaveProperty("presence");
    });

    it("means nothing for a thing that was seen later", () => {
      const world = see(emptyWorld, fromMission("o857"));
      expect(see(world, gone)).toBe(world);
    });

    it("does not say that an empty deck is gone", () => {
      const world = see(emptyWorld, fromMission("o710"));
      expect(see(world, fromMission("o711"))).toBe(world);
    });

    it("does not say that an empty zone is gone", () => {
      const world = { ...emptyWorld, zones: { home_base: {} } };
      expect(see(world, { ...gone, subject: "home_base" })).toBe(world);
    });
  });

  describe("another map session", () => {
    const moved = { ...red, observation_id: "o900", captured_at: red.captured_at + 100, pose: { ...red.pose, map_session: "m12.s2" } };

    it("empties the world, because places of two maps do not fit together", () => {
      const world = see(emptyWorld, fromMission("o1"), moved);
      expect(world.session).toBe("m12.s2");
      expect(world.robots).toEqual({});
      expect(Object.keys(world.objects)).toEqual(["box_17"]);
    });

    it("ignores a late message of the map before", () => {
      const world = see(emptyWorld, moved);
      expect(see(world, red)).toBe(world);
    });
  });
});

describe("applyChange", () => {
  it("adds the state to the fact of the same observation and keeps where it came from", () => {
    const world = applyChange(see(emptyWorld, red), change({}, belief({ property: "color", value: "red", seen_by: ["drone-01"] })));
    expect(world.objects.box_17.facts.color).toMatchObject({ state: "observed", stream: "color", filter: "red_patch", hasPicture: true });
  });

  it("gives the same fact when the belief is faster than the observation", () => {
    const told = change({}, belief({ property: "color", value: "red" }));
    const late = see(applyChange(emptyWorld, told), red);
    const early = applyChange(see(emptyWorld, red), told);
    expect(late.objects.box_17.facts.color).toEqual(early.objects.box_17.facts.color);
  });

  it("knows only the robots of a belief whose observation it never saw", () => {
    const one = applyChange(emptyWorld, change({}, belief({ property: "color", value: "red" })));
    expect(one.objects.box_17.facts.color).toMatchObject({ observer: "drone-01", stream: null, filter: null, hasPicture: false });
    const two = applyChange(emptyWorld, change({}, belief({ property: "color", value: "red", seen_by: ["drone-01", "rover-01"] })));
    expect(two.objects.box_17.facts.color).toMatchObject({ observer: null, seenBy: ["drone-01", "rover-01"] });
  });

  it("asks for a belief again after a newer observation", () => {
    const world = applyChange(see(emptyWorld, red), change({}, belief({ property: "color", value: "red" })));
    expect(see(world, fromMission("o857")).objects.box_17.facts.color).toMatchObject({ state: null, observationId: "o857" });
  });

  it("changes only the state of a pose, which comes without its numbers", () => {
    const stale = change({}, belief({ property: "pose", state: "stale" }));
    const world = applyChange(see(emptyWorld, red), stale);
    expect(world.objects.box_17.facts.pose).toMatchObject({ value: red.pose, state: "stale", observer: "drone-01" });
    expect(applyChange(emptyWorld, stale)).toBe(emptyWorld);
  });

  it("shows the box of the sample mission as predicted on the driving mule", () => {
    const predicted = allChanges().find((c) => c.belief?.state === "predicted");
    const world = applyChange(see(emptyWorld, onDeck), predicted);
    expect(world.objects.box_17.relations["on:mule-01/deck"]).toMatchObject({
      state: "predicted",
      observer: "rover-01",
      capturedAt: 1798114636,
      storedAt: 1798114660.2,
    });
  });

  it("reads ROS 2 times", () => {
    const time = (seconds) => ({ sec: Math.floor(seconds), nanosec: 500000000 });
    const told = change({ stored_at: time(1798114153) }, belief({ property: "color", value: "red", captured_at: time(1798114150) }));
    const { color } = applyChange(emptyWorld, told).objects.box_17.facts;
    expect(color).toMatchObject({ capturedAt: 1798114150.5, storedAt: 1798114153.5 });
  });

  it("ignores a change that was stored before the known fact", () => {
    const world = see(emptyWorld, red);
    expect(applyChange(world, change({ stored_at: red.stored_at - 1 }, belief({ property: "color", value: "blue" })))).toBe(world);
  });

  it("removes a fact, a relation and a whole thing that the store takes back", () => {
    const world = see(emptyWorld, red, onDeck);
    const later = { kind: "retracted", stored_at: 1798114700 };
    const noColor = applyChange(world, change(later, belief({ property: "color" })));
    expect(Object.keys(noColor.objects.box_17.facts)).toEqual(["pose"]);
    const noDeck = applyChange(world, change(later, belief({ relation: "on", value: "mule-01/deck" })));
    expect(noDeck.objects.box_17.relations).toEqual({});
    expect(applyChange(world, change({ ...later, thing: "entity" })).objects).toEqual({});
  });

  it("does not remove what it does not know, or what was seen later", () => {
    const world = see(emptyWorld, red);
    const early = { kind: "retracted", stored_at: red.stored_at - 1 };
    expect(applyChange(world, change({ ...early, thing: "entity" }))).toBe(world);
    expect(applyChange(world, change({ ...early, thing: "entity", name: "box_18" }))).toBe(world);
    expect(applyChange(world, change({ kind: "retracted" }, belief({ property: "class" })))).toBe(world);
  });

  it("ignores plans, matches, missions, new empty things and a belief about nothing", () => {
    for (const thing of ["plan", "match", "mission"]) expect(applyChange(emptyWorld, change({ thing, name: "x" }))).toBe(emptyWorld);
    expect(applyChange(emptyWorld, change({ kind: "created", thing: "entity" }))).toBe(emptyWorld);
    expect(applyChange(emptyWorld, change({}, belief({ value: "red" })))).toBe(emptyWorld);
  });
});

it("ends the sample mission with the red box on the mule", () => {
  const world = allChanges().reduce(applyChange, see(emptyWorld, ...allObservations()));
  expect(Object.keys(world.robots).sort()).toEqual(["drone-01", "mule-01", "rover-01"]);
  expect(world.objects.box_17.facts.color.value).toBe("red");
  expect(world.objects.box_17.relations["on:mule-01/deck"].observer).toBe("drone-01");
  expect(world.objects.box_17.facts).not.toHaveProperty("presence");
});
