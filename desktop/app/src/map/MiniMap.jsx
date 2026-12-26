// The small map beside the running mission: the live world as a picture that opens the Map tab.
import { useSlice } from "../api/store.js";
import { useWorld } from "../api/world.js";
import { go } from "../shell/route.js";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { MapCanvas } from "./MapCanvas.jsx";
import { isEmptyWorld, mapLabel } from "./worldText.js";

export function MiniMap({ height = 220 }) {
  const world = useWorld();
  const door = useSlice("conn").door2;
  const down = door.up === false;
  return (
    <div>
      {down && (
        <div className="mb-2">
          <ServiceDown compact service="door2" since={door.since} />
        </div>
      )}
      <div className="relative">
        <div className={down ? "opacity-50" : ""}>
          <MapCanvas height={height} label={mapLabel(world)} world={world} />
        </div>
        <button aria-label="Open the Map tab" className="absolute inset-0 rounded-xl" onClick={() => go("map")} type="button" />
      </div>
      {!down && isEmptyWorld(world) && (
        <p className="mt-2 text-[13px] text-faint">{door.up ? "Nothing has been seen yet." : "Connecting to the live map feed."}</p>
      )}
    </div>
  );
}
