// Builds the picture of the world for the map from observations and world changes. Pure functions, no I/O.

/** The same shape as the first value of the slice "world" in store.js. */
export const emptyWorld = { objects: {}, robots: {}, sightings: {}, zones: {}, session: null };

const ROBOT_ID = /^[a-z]+-[0-9]{2}$/;
const GONE = "not_at_last_location";

const groupOf = (name) => (ROBOT_ID.test(name) ? "robots" : "objects");

/** For a surface or a zone an absence means "found empty", so the place itself is still there. */
const isPlace = (world, name) => name.includes("/") || Object.hasOwn(world.zones, name);

/** Times are numbers on the shared pages and { sec, nanosec } in ROS 2 messages. */
function seconds(time) {
  if (time === null || time === undefined) return null;
  if (typeof time === "number") return time || null;
  return (time.sec ?? 0) + (time.nanosec ?? 0) / 1e9 || null;
}

const allFacts = (thing) => [...Object.values(thing.facts), ...Object.values(thing.relations)];

function without(record, key) {
  const { [key]: _gone, ...rest } = record;
  return rest;
}

function changeThing(world, group, name, change) {
  const old = world[group][name] ?? { name, facts: {}, relations: {} };
  const next = change(old);
  return next === old ? world : { ...world, [group]: { ...world[group], [name]: next } };
}

const putFact = (thing, part, key, fact) => ({ ...thing, [part]: { ...thing[part], [key]: fact } });

/** Newer data replaces older data, never the other way round. */
function putSeen(thing, part, key, fact) {
  const known = thing[part][key];
  if (!known) return putFact(thing, part, key, fact);
  if (known.capturedAt > fact.capturedAt) return thing;
  if (fact.observationId && known.observationId === fact.observationId) {
    // The observation came a second time, or its belief was faster. The state of the belief stays.
    if (known.stream) return thing;
    return putFact(thing, part, key, { ...fact, state: known.state, seenBy: known.seenBy, storedAt: known.storedAt });
  }
  return putFact(thing, part, key, fact);
}

function putPose(thing, fact) {
  const next = putSeen(thing, "facts", "pose", fact);
  const gone = next.facts.presence;
  const seenAgain = next !== thing && gone?.value === GONE && gone.capturedAt < fact.capturedAt;
  return seenAgain ? { ...next, facts: without(next.facts, "presence") } : next;
}

function putGone(thing, fact) {
  return thing.facts.pose?.capturedAt > fact.capturedAt ? thing : putSeen(thing, "facts", "presence", fact);
}

function newestCapture(world) {
  const things = ["objects", "robots", "sightings"].flatMap((group) => Object.values(world[group]));
  return Math.max(-Infinity, ...things.flatMap(allFacts).map((fact) => fact.capturedAt));
}

export function applyObservation(world, observation) {
  const { subject, track, kind, property, value, relation, other, pose, size, observer } = observation;
  const name = subject ?? track;
  if (!name) return world;

  let next = world;
  const capturedAt = seconds(observation.captured_at);
  const session = pose?.map_session;
  if (session && session !== world.session) {
    // Positions of two maps do not fit together. A late message of the map before changes nothing.
    if (world.session && capturedAt < newestCapture(world)) return world;
    next = world.session ? { ...emptyWorld, session } : { ...world, session };
  }

  const fact = (factValue) => ({
    value: factValue,
    state: null,
    observer,
    stream: observation.stream,
    filter: observation.filter.filter_id,
    score: observation.score ?? null,
    capturedAt,
    storedAt: seconds(observation.stored_at) ?? capturedAt,
    observationId: observation.observation_id ?? null,
    seenBy: [observer],
    hasPicture: Boolean(observation.evidence?.picture_id),
  });

  if (kind === "absence") {
    if (!subject || isPlace(next, subject)) return next;
    return changeThing(next, groupOf(subject), subject, (thing) => putGone(thing, fact(GONE)));
  }

  // The track has a name now, so it is no nameless sighting any more.
  if (subject && track && next.sightings[track]) next = { ...next, sightings: without(next.sightings, track) };

  return changeThing(next, subject ? groupOf(subject) : "sightings", name, (old) => {
    let thing = old;
    if (pose) thing = putPose(thing, fact(pose));
    if (size) thing = putSeen(thing, "facts", "size", fact(size));
    if (subject && property && value !== undefined) thing = putSeen(thing, "facts", property, fact(value));
    if (subject && relation && other) thing = putSeen(thing, "relations", `${relation}:${other}`, fact(other));
    return thing;
  });
}

function removeThing(world, name, storedAt) {
  const group = groupOf(name);
  const thing = world[group][name];
  if (!thing || allFacts(thing).some((fact) => fact.storedAt > storedAt)) return world;
  return { ...world, [group]: without(world[group], name) };
}

function believed(belief, known, storedAt) {
  const ids = belief.observation_ids ?? [];
  const seenBy = belief.seen_by ?? [];
  const base = { state: belief.state, capturedAt: seconds(belief.captured_at), storedAt, seenBy };
  // The belief rests on the observation that is already here: that one knows the stream, the filter and the picture.
  if (known && ids.includes(known.observationId)) return { ...known, ...base, value: belief.value };
  return {
    value: belief.value,
    observer: seenBy.length === 1 ? seenBy[0] : null,
    stream: null,
    filter: null,
    score: null,
    observationId: ids[0] ?? null,
    hasPicture: false,
    ...base,
  };
}

export function applyChange(world, change) {
  const storedAt = seconds(change.stored_at);
  const retracted = change.kind === "retracted";
  if (change.thing === "entity") return retracted ? removeThing(world, change.name, storedAt) : world;
  if (change.thing !== "belief") return world;

  // Belief.msg has no optional fields: what does not apply is an empty string.
  const { belief } = change;
  const subject = belief.subject || change.name;
  const part = belief.relation ? "relations" : "facts";
  const key = belief.relation ? `${belief.relation}:${belief.value}` : belief.property;
  if (!subject || !key) return world;

  const group = groupOf(subject);
  const known = world[group][subject]?.[part][key];
  if (known?.storedAt > storedAt) return world;
  if (retracted) {
    if (!known) return world;
    return changeThing(world, group, subject, (thing) => ({ ...thing, [part]: without(thing[part], key) }));
  }
  if (!belief.value) {
    // A pose or a size comes without its numbers. Only the state of the known one changes.
    if (!known) return world;
    const seenBy = belief.seen_by?.length ? belief.seen_by : known.seenBy;
    return changeThing(world, group, subject, (thing) => putFact(thing, part, key, { ...known, state: belief.state, seenBy, storedAt }));
  }
  return changeThing(world, group, subject, (thing) => putFact(thing, part, key, believed(belief, known, storedAt)));
}
