// "Why?": the saved picture behind a proof or a question, with the robot, the sensor and the time. Without one, it says so.
import { useState } from "react";
import { pictureUrl } from "../api/exec.js";
import { Dialog } from "../ui/Dialog.jsx";
import { clock } from "../ui/text.js";

const LIDARS = new Set(["lidar", "scan"]); // the streams of the rover's and the mule's lidar

function source({ robotId, sensor, capturedAt }) {
  return [robotId, sensor, capturedAt !== undefined && clock(capturedAt)].filter(Boolean).join(", ");
}

function Evidence({ item, missionId }) {
  const [missing, setMissing] = useState(false);
  const from = source(item);
  const picture = item.hasPicture && item.observationId;
  return (
    <li className="border-t border-line py-3 first:border-t-0 first:pt-0">
      {from && <p className="text-[14px] font-medium">{from}</p>}
      {item.words && <p className="text-[14px] text-muted">{item.words}</p>}
      {!picture && (
        <p className="text-[14px] text-muted">
          {!item.words && LIDARS.has(item.sensor) && "Seen by the lidar. "}There is no picture.
        </p>
      )}
      {picture && missing && <p className="text-[14px] text-warn">The picture is not in the mission folder.</p>}
      {picture && !missing && (
        <img
          alt={`What ${item.robotId ?? "the robot"} saw, observation ${item.observationId}`}
          className="mt-2 max-h-[60vh] w-full rounded-lg bg-panel object-contain"
          onError={() => setMissing(true)}
          src={pictureUrl(missionId, item.observationId)}
        />
      )}
    </li>
  );
}

export function WhyDialog({ missionId, title, evidence, onClose }) {
  return (
    <Dialog onClose={onClose} title={title} wide>
      {evidence.length === 0 ? (
        <p className="text-muted">Nothing was seen for this yet.</p>
      ) : (
        <ul>
          {evidence.map((item, i) => (
            <Evidence item={item} key={item.observationId ?? i} missionId={missionId} />
          ))}
        </ul>
      )}
    </Dialog>
  );
}
