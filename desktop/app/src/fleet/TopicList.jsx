// Lists what the robot sends, from its package, with a simple viewer for values and pictures.
import { useState } from "react";
import { useNow } from "../api/time.js";
import { label, means } from "../api/words.js";
import { CameraView } from "../manual/CameraView.jsx";
import { href } from "../shell/route.js";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { number } from "../ui/text.js";
import { ValueViewer } from "./ValueViewer.jsx";

const KIND = "package:stream_kind";
const CAMERAS = new Set(["color_camera", "mono_camera"]);
const ON_THE_MAP = new Set(["lidar_2d", "lidar_3d", "depth_camera"]);

/* Four times a second, because the age of a picture shows tenths of a second. */
const Picture = ({ topic }) => <CameraView now={useNow(250)} topic={topic} />;

function viewerOf({ kind, topic }, channels) {
  if (!topic) return null;
  if (CAMERAS.has(kind)) return { name: "picture", View: Picture };
  return channels.some((c) => c.topic === topic && c.encoding === "json") ? { name: "value", View: ValueViewer } : null;
}

function proves(list) {
  if (!list?.length) return "Proves nothing";
  return `Proves ${list.map((value) => label("perception:property", value).toLowerCase()).join(", ")}`;
}

function Stream({ stream, channels }) {
  // The open viewer itself, so that it stays when the live map feed falls silent and offers no topic.
  const [open, setOpen] = useState(null);
  const { id, kind, topic, mavlink_message: message, rate_hz: rate, can_prove } = stream;
  const viewer = open ?? viewerOf(stream, channels);
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1">
          <p className="break-all font-mono text-[14px]" translate="no">
            {topic ?? message ?? id}
          </p>
          <p className="flex flex-wrap gap-x-4 text-[13px] text-muted">
            <span title={means(KIND, kind)}>{label(KIND, kind)}</span>
            <span>{rate === undefined ? "Rate not reported" : number(rate, "Hz", 1)}</span>
            <span>{proves(can_prove)}</span>
          </p>
        </div>
        {viewer && (
          <Button aria-expanded={Boolean(open)} onClick={() => setOpen(open ? null : viewer)} title={`${topic}`}>
            {`${open ? "Hide" : "Show"} ${viewer.name}`}
          </Button>
        )}
        {ON_THE_MAP.has(kind) && (
          <a className="btn btn-secondary" href={href("map")}>
            Open in the Map tab
          </a>
        )}
      </div>
      {open && (
        <div className="mt-3 max-w-[640px]">
          <open.View topic={topic} />
        </div>
      )}
    </li>
  );
}

export function TopicList({ pkg, channels }) {
  if (!pkg) return <ServiceDown service="composer" />;
  return (
    <Card title="Topics">
      {pkg.streams.length === 0 ? (
        <p className="text-[14px] text-muted">The package of this robot names no topic.</p>
      ) : (
        <ul className="divide-y divide-line">
          {pkg.streams.map((stream) => (
            <Stream channels={channels ?? []} key={stream.id} stream={stream} />
          ))}
        </ul>
      )}
    </Card>
  );
}
