// Turns the things and facts of the shared world into words, and picks the look of each belief state. Pure functions.
import { label, values } from "../api/words.js";
import { clock, degrees, number, partWords } from "../ui/text.js";

const NO_STATE = { word: "State not reported", tone: "faint", stroke: "faint", fill: "transparent", dash: [2, 3], width: 1.5 };

/* A state that this app's list does not have. */
const UNKNOWN = { tone: "warn", stroke: "warn", fill: "transparent", dash: [2, 3], width: 1.5 };

/* stroke is a name in the colors that drawWorld gets. fill is that colour, see-through, or nothing. */
const LOOKS = {
  observed: { tone: "live", stroke: "live", fill: "live", dash: [], width: 2 },
  predicted: { tone: "muted", stroke: "predicted", fill: "predicted", dash: [6, 4], width: 2 },
  stale: { tone: "faint", stroke: "faint", fill: "transparent", dash: [], width: 1 },
  contested: { tone: "warn", stroke: "warn", fill: "warn", dash: [], width: 2 },
  declared: { tone: "muted", stroke: "ink", fill: "transparent", dash: [], width: 2 },
};

const LIST = "perception:belief_state";
const GONE = "not_at_last_location";

/** A value of a closed list inside a sentence: "not_red" -> "not red". */
export const listWord = (list, value) => label(list, value).toLowerCase();

/** state: a value of perception:belief_state, or null when only an observation told the fact. */
export function statusLook(state) {
  if (state === null || state === undefined) return NO_STATE;
  if (state === "predicted") return { word: "Predicted, not seen", ...LOOKS.predicted };
  return { word: label(LIST, state), ...(LOOKS[state] ?? UNKNOWN) };
}

export const allFacts = (thing) => [...Object.values(thing.facts), ...Object.values(thing.relations)];

const newestOf = (facts) => facts.reduce((best, fact) => (best && (best.capturedAt ?? 0) >= (fact.capturedAt ?? 0) ? best : fact), null);

/* Two of them can come from the same picture. Then the one that says more stands first. */
const PLACE_ORDER = ["held_by", "on", "pose", "in", "gone"];

/** Where the thing is by the newest fact that says so: { kind, other, fact } or null. */
export function thingPlace(thing) {
  const places = Object.entries(thing.relations).map(([key, fact]) => ({
    kind: key.slice(0, key.indexOf(":")),
    other: key.slice(key.indexOf(":") + 1),
    fact,
  }));
  if (thing.facts.pose) places.push({ kind: "pose", other: null, fact: thing.facts.pose });
  if (thing.facts.presence?.value === GONE) places.push({ kind: "gone", other: null, fact: thing.facts.presence });
  places.sort((a, b) => (b.fact.capturedAt ?? 0) - (a.fact.capturedAt ?? 0) || PLACE_ORDER.indexOf(a.kind) - PLACE_ORDER.indexOf(b.kind));
  return places[0] ?? null;
}

/** One state for the whole thing: a conflict in any fact counts first, then the state of its place. */
export function thingState(thing) {
  const facts = allFacts(thing);
  if (facts.some((fact) => fact.state === "contested")) return "contested";
  return (thingPlace(thing)?.fact ?? newestOf(facts))?.state ?? null;
}

/** The robots that saw it, or null when nobody named them. */
export const seenBy = (fact) => (fact.seenBy?.length ? fact.seenBy.join(", ") : (fact.observer ?? null));

/** The newest sighting behind any fact of the thing, or null; by can be null. A declared fact was seen by nobody, a predicted one only worked out. */
export function lastSeen(thing) {
  const fact = newestOf(allFacts(thing).filter((f) => f.state !== "declared" && f.capturedAt));
  return fact && { by: seenBy(fact), at: fact.capturedAt, predicted: fact.state === "predicted" };
}

const relationWords = (relation, other) => `${listWord("perception:relation", relation)} ${partWords(other)}`;

function placeWords(place) {
  if (!place) return "place not reported";
  if (place.kind === "gone") return "not at its last place";
  if (place.kind !== "pose") return relationWords(place.kind, place.other);
  const { x_m, y_m } = place.fact.value;
  return `at x ${number(x_m, "m")}, y ${number(y_m, "m")}`;
}

/** "red box, on the deck of mule-01". What is not known is left out; a robot or a robot part has only its place. */
export function thingWords(thing) {
  const { color, class: kind } = thing.facts;
  const what = [color && listWord("perception:color_name", color.value), kind && listWord("perception:object_class", kind.value)].filter(Boolean).join(" ");
  return [what, placeWords(thingPlace(thing))].filter(Boolean).join(", ");
}

const sizeText = ({ length_m, width_m, height_m }) => `${number(length_m, "", 3)} × ${number(width_m, "", 3)} × ${number(height_m, "m", 3)}`;

function poseText({ x_m, y_m, z_m, yaw_rad, sigma_x_m, sigma_y_m }) {
  const parts = [`x ${number(x_m, "m")}`, `y ${number(y_m, "m")}`];
  if (z_m !== undefined) parts.push(`z ${number(z_m, "m")}`);
  parts.push(yaw_rad === undefined ? "heading not reported" : `heading ${degrees(yaw_rad)}`);
  const sigmas = [sigma_x_m, sigma_y_m].filter(Number.isFinite);
  parts.push(sigmas.length === 2 ? `error ${number(Math.max(...sigmas), "m", 3)}` : "error not reported");
  return parts.join(", ");
}

function factValue(property, value) {
  if (property === "pose") return poseText(value);
  if (property === "size") return sizeText(value);
  if (property === "presence") return label("perception:presence", value);
  if (property === "color") return listWord("perception:color_name", value);
  if (property === "class") return listWord("perception:object_class", value);
  return String(value);
}

/** The rows of the card: properties in the order of the shared page, then relations. [{ key, name, value, fact }] */
export function factRows(thing) {
  const order = values("perception:property").map((entry) => entry.value);
  const facts = Object.entries(thing.facts)
    .sort(([a], [b]) => order.indexOf(a) - order.indexOf(b))
    .map(([key, fact]) => ({ key, name: label("perception:property", key), value: factValue(key, fact.value), fact }));
  const relations = Object.entries(thing.relations).map(([key, fact]) => {
    const [relation] = key.split(":");
    return { key, name: label("perception:relation", relation), value: key.slice(relation.length + 1), fact };
  });
  return [...facts, ...relations];
}

/** Who said it, with what and when. A predicted or declared fact never reads as seen. */
export function sourceWords(fact) {
  if (fact.state === "declared") return "true by definition, seen by nobody";
  const by = seenBy(fact);
  const verb = fact.state === "predicted" ? "worked out from what was seen by" : "seen by";
  const parts = [by ? `${verb} ${by}` : "observer not reported"];
  if (fact.stream) parts.push(`stream ${fact.stream}`);
  if (fact.filter) parts.push(`filter ${fact.filter}`);
  parts.push(clock(fact.capturedAt) || "time not reported");
  return parts.join(", ");
}

const count = (n, one, many) => `${n} ${n === 1 ? one : many}`;

export const isPart = (name) => name.includes("/");

/** What the canvas shows, for people who cannot see it. */
export function mapLabel(world) {
  const objects = Object.keys(world.objects).filter((name) => !isPart(name)).length;
  return `Map with ${count(Object.keys(world.robots).length, "robot", "robots")} and ${count(objects, "object", "objects")}`;
}

export const isEmptyWorld = (world) => ["objects", "robots", "sightings"].every((group) => Object.keys(world[group]).length === 0);
