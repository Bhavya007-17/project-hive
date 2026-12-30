// Shows the latest picture of one robot camera with its age. An old picture stays on screen and is marked as old.
import { useCamera } from "../api/camera.js";
import { useSlice } from "../api/store.js";
import { Chip } from "../ui/Chip.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { duration, number } from "../ui/text.js";

/* Start value: five missing pictures at 5 a second. */
export const CAMERA_OLD_S = 1;

function Age({ at, now }) {
  if (!Number.isFinite(at) || !Number.isFinite(now)) return <Chip tone="warn">age not reported</Chip>;
  const age = Math.max(0, now - at);
  const old = age > CAMERA_OLD_S;
  const text = age < 60 ? number(age, "s", 1) : duration(age);
  return (
    <Chip dot tone={old ? "danger" : "live"}>
      {old ? `old picture, ${text}` : `${text} old`}
    </Chip>
  );
}

export function CameraView({ topic, now }) {
  const { offered, url, at } = useCamera(topic);
  const door = useSlice("conn").door2;
  const down = door.up === false;
  const old = down || (Number.isFinite(at) && now - at > CAMERA_OLD_S);

  return (
    <div className="space-y-2">
      {down && <ServiceDown service="door2" since={door.since} />}
      {url ? (
        <figure className="relative overflow-hidden rounded-xl border border-line bg-panel">
          <img alt={`Camera picture of ${topic}`} className={`block w-full ${old ? "opacity-60" : ""}`} src={url} />
          <figcaption className="absolute left-2 top-2">
            <Age at={at} now={now} />
          </figcaption>
        </figure>
      ) : (
        !down && (
          <p className="text-[14px] text-muted" role="status">
            {offered || door.up !== true ? "Waiting for the first picture." : "The live map feed does not offer this camera."}
          </p>
        )
      )}
      {url && !down && !offered && (
        <p className="text-[14px] text-warn" role="status">
          The live map feed does not offer this camera any more.
        </p>
      )}
    </div>
  );
}
