// Shows the last message of one topic of the live map feed as a list of names and values, with its age.
import { useState } from "react";
import { useSlice } from "../api/store.js";
import { serverNow, useNow } from "../api/time.js";
import { useChannel, useChannels } from "../api/world.js";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { ago } from "../ui/text.js";
import { valueRows } from "./fleetModel.js";

const MAX_ROWS = 40;

function Rows({ topic, message }) {
  const rows = valueRows(message);
  const more = rows.length - MAX_ROWS;
  return (
    <>
      <dl aria-label={`Last message of ${topic}`} className="grid gap-x-4 gap-y-1 font-mono text-[13px] sm:grid-cols-[auto_minmax(0,1fr)]">
        {rows.slice(0, MAX_ROWS).map(([name, value]) => (
          <div className="contents" key={name}>
            <dt className="break-all text-faint">{name}</dt>
            <dd className="break-all">{value}</dd>
          </div>
        ))}
      </dl>
      {more > 0 && <p className="mt-2 text-[13px] text-muted">{more} more values are not shown.</p>}
    </>
  );
}

export function ValueViewer({ topic }) {
  const message = useChannel(topic);
  const offered = useChannels().some((c) => c.topic === topic && c.encoding === "json");
  const door = useSlice("conn").door2;
  const now = useNow();
  // The feed gives no time with a message, so the age counts from its arrival.
  const [last, setLast] = useState({ message: null, at: null });
  if (message !== last.message) setLast({ message, at: serverNow() });

  const down = door.up === false;
  return (
    <div className="space-y-2">
      {down && <ServiceDown service="door2" since={door.since} />}
      {!down && !offered && <p className="text-[14px] text-warn">The live map feed does not offer this topic any more.</p>}
      {message === null ? (
        !down && offered && <p className="text-[14px] text-muted">Waiting for the first message.</p>
      ) : (
        <div className={down || !offered ? "opacity-60" : ""}>
          <Rows message={message} topic={topic} />
          <p className="mt-2 text-[13px] text-faint">From the live map feed, {ago(last.at, now)}.</p>
        </div>
      )}
    </div>
  );
}
