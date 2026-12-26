// The list of everything the robots know about: robots, objects, robot parts and sightings without a name.
import { Chip } from "../ui/Chip.jsx";
import { Fold } from "../ui/Fold.jsx";
import { ago } from "../ui/text.js";
import { isPart, lastSeen, statusLook, thingState, thingWords } from "./worldText.js";

const byName = (a, b) => a.name.localeCompare(b.name, "en", { numeric: true });

function seenWords(seen, now) {
  if (!seen) return "Last sighting not reported";
  const verb = seen.predicted ? "Worked out from what was seen by" : "Last seen by";
  return `${verb} ${seen.by ?? "a robot that is not reported"} ${ago(seen.at, now)}`;
}

function Row({ thing, chosen, onChoose, now }) {
  const look = statusLook(thingState(thing));
  const edge = chosen ? "border-coral" : "border-line hover:border-line-strong";
  return (
    <li>
      <button
        aria-pressed={chosen}
        className={`w-full rounded-xl border bg-card px-3 py-2.5 text-left ${edge}`}
        onClick={() => onChoose(thing.name)}
        type="button"
      >
        <span className="flex flex-wrap items-center justify-between gap-2">
          <span className="font-mono text-[14px] font-semibold">{thing.name}</span>
          <Chip dot tone={look.tone}>
            {look.word}
          </Chip>
        </span>
        <span className="mt-1 block break-words text-[14px] text-muted">{thingWords(thing)}</span>
        <span className="mt-0.5 block text-[13px] text-faint">
          {seenWords(lastSeen(thing), now)}
        </span>
      </button>
    </li>
  );
}

function Rows({ things, chosen, onChoose, now }) {
  return (
    <ul className="space-y-2">
      {things.map((thing) => (
        <Row chosen={thing.name === chosen} key={thing.name} now={now} onChoose={onChoose} thing={thing} />
      ))}
    </ul>
  );
}

function Group({ title, things, ...rest }) {
  if (things.length === 0) return null;
  return (
    <section>
      <h3 className="mb-2 text-[14px] font-semibold text-muted">{title}</h3>
      <Rows things={things} {...rest} />
    </section>
  );
}

/** stale: the live map feed is down, so the list is faded. */
export function ObjectList({ world, chosen, onChoose, now, stale = false }) {
  const objects = Object.values(world.objects).sort(byName);
  const sightings = Object.values(world.sightings).sort(byName);
  const rest = { chosen, onChoose, now };
  return (
    <div className={`space-y-5 ${stale ? "opacity-50" : ""}`}>
      <Group things={Object.values(world.robots).sort(byName)} title="Robots" {...rest} />
      <Group things={objects.filter((thing) => !isPart(thing.name))} title="Objects" {...rest} />
      <Group things={objects.filter((thing) => isPart(thing.name))} title="Robot parts" {...rest} />
      {sightings.length > 0 && (
        <Fold count={sightings.length} title="Sightings without a name yet">
          <Rows things={sightings} {...rest} />
        </Fold>
      )}
    </div>
  );
}
