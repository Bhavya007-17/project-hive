// The Map tab: the 3D viewer, the small map, the list of things and the card of the chosen one. It only shows, it commands nothing.
import { useState } from "react";
import { useMission, useSim } from "../api/hooks.js";
import { useSlice } from "../api/store.js";
import { useNow } from "../api/time.js";
import { useWorld } from "../api/world.js";
import { go } from "../shell/route.js";
import { Empty } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { SimTag } from "../ui/SimTag.jsx";
import { LichtblickFrame, viewerUrl } from "./LichtblickFrame.jsx";
import { MapCanvas } from "./MapCanvas.jsx";
import { ObjectCard } from "./ObjectCard.jsx";
import { ObjectList } from "./ObjectList.jsx";
import { ViewRequest } from "./ViewRequest.jsx";
import { isEmptyWorld, mapLabel } from "./worldText.js";

const choose = (name) => go("map", name);

function findThing(world, name) {
  for (const group of ["robots", "objects", "sightings"]) {
    if (Object.hasOwn(world[group], name)) return { group, thing: world[group][name] };
  }
  return null;
}

/* Observations are numbered anew in every mission, so a number means something only in the folder of the mission that made this map ("m12.s1"). */
const missionOf = (world, mission) => world.session?.split(".")[0] ?? mission?.mission_id;

function NothingYet({ door, mission, exec }) {
  if (door.up === false) return null;
  if (door.up === null) return <Empty title="Connecting to the live map feed" />;
  if (!mission && exec.up) return <Empty title="The map starts with a mission">Type a goal on the Mission tab.</Empty>;
  return <Empty title="Nothing has been seen yet" />;
}

function Chosen({ name, world, now, missionId, onAskView }) {
  const found = findThing(world, name);
  if (!found) return <Empty title={`${name} is not on the map`}>Choose a thing from the list.</Empty>;
  const { group, thing } = found;
  return <ObjectCard key={name} missionId={missionId} now={now} onAskView={group === "sightings" ? undefined : onAskView} thing={thing} />;
}

export default function MapTab({ chosen }) {
  const world = useWorld();
  const door = useSlice("conn").door2;
  const { state: mission, conn: exec } = useMission();
  const sim = useSim();
  const now = useNow();
  const [asking, setAsking] = useState(null);
  const down = door.up === false;
  const empty = isEmptyWorld(world);

  return (
    <div className="px-4 pb-10 pt-8 sm:px-8">
      <header className="mb-6 flex items-center gap-3">
        <h1 className="font-display text-[clamp(32px,3.4vw,48px)] leading-[1.05] tracking-display">Shared perception</h1>
        {sim && <SimTag />}
      </header>
      {down && (
        <div className="mb-4">
          <ServiceDown service="door2" since={door.since} />
        </div>
      )}
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
        <div className="min-w-0 space-y-4">
          <LichtblickFrame src={viewerUrl()} />
          <div className={down ? "opacity-50" : ""}>
            <MapCanvas chosen={chosen} height={320} label={mapLabel(world)} onChoose={choose} world={world} />
          </div>
        </div>
        <div className="min-w-0 space-y-5">
          {chosen && !empty && (
            <div className={down ? "opacity-50" : ""}>
              <Chosen missionId={missionOf(world, mission)} name={chosen} now={now} onAskView={() => setAsking(chosen)} world={world} />
            </div>
          )}
          {empty ? (
            <NothingYet door={door} exec={exec} mission={mission} />
          ) : (
            <ObjectList chosen={chosen} now={now} onChoose={choose} stale={down} world={world} />
          )}
        </div>
      </div>
      {asking && <ViewRequest onClose={() => setAsking(null)} robots={Object.keys(world.robots).sort()} target={asking} />}
    </div>
  );
}
