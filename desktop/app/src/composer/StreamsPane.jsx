// The data the robot sends: what it is, how often it comes, and what it may prove.
import { label, means } from "../api/words.js";
import { Chip } from "../ui/Chip.jsx";
import { Empty } from "../ui/Section.jsx";
import { number } from "../ui/text.js";
import { SourceLink } from "./SourceLink.jsx";
import { factTone, quantityText } from "./reviewModel.js";

const STAMP = {
  capture: "at the capture",
  arrival_at_robot_computer: "when it reaches the robot's computer",
  arrival_at_desktop: "when it reaches the desktop",
  unknown: "Unknown",
};

const perSecond = (bytes) => (bytes < 1000 ? number(bytes, "B/s", 0) : number(bytes / 1000, "kB/s", 0));

function mountText({ parent, x_m, y_m, z_m, roll_rad, pitch_rad, yaw_rad }) {
  const place = [x_m, y_m, z_m].map((n) => quantityText(n)).join(", ");
  return `${place} m; ${[roll_rad, pitch_rad, yaw_rad].map((n) => quantityText(n, "rad")).join(", ")} on ${parent}`;
}

function Line({ name, warn, children }) {
  return (
    <div className="flex flex-wrap gap-x-2 text-[14px]">
      <dt className="text-faint">{name}</dt>
      <dd className={`min-w-0 break-words ${warn ? "text-warn" : ""}`}>{children}</dd>
    </div>
  );
}

function Stream({ card, inputs }) {
  const picture = card.width_px && card.height_px ? `${card.width_px} x ${card.height_px}` : null;
  return (
    <li className="border-t border-line py-3 first:border-t-0">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h4 className="font-semibold">{card.id}</h4>
        <span className="text-[14px] text-muted" title={means("package:stream_kind", card.kind)}>
          {label("package:stream_kind", card.kind)}
        </span>
      </div>
      <p className="mt-1 break-words font-mono text-[13px] text-muted">{card.topic ?? card.mavlink_message ?? "not reported"}</p>
      <dl className="mt-2 grid gap-x-6 gap-y-1 sm:grid-cols-2">
        <Line name="Rate">{number(card.rate_hz, "Hz")}</Line>
        <Line name="Size">{perSecond(card.bytes_per_s)}</Line>
        {picture && <Line name="Picture">{picture}</Line>}
        <Line name="Time stamp" warn={card.stamp_means === "unknown"}>
          {STAMP[card.stamp_means] ?? "not reported"}
        </Line>
        <Line name="May prove">{card.can_prove.map((what) => label("perception:property", what)).join(", ") || "nothing"}</Line>
        {card.part && <Line name="Position on the robot">{card.mount ? mountText(card.mount) : "not reported"}</Line>}
      </dl>
      {card.field_status.map((entry) => (
        <div className="mt-2 flex flex-wrap items-center gap-2 text-[13px] text-muted" key={entry.fields.join()}>
          <Chip title={means("package:fact_status", entry.status)} tone={factTone(entry.status)}>
            {label("package:fact_status", entry.status)}
          </Chip>
          <span className="min-w-0 break-words">{entry.fields.join(", ")}</span>
          {entry.source && <SourceLink inputs={inputs} source={entry.source} />}
        </div>
      ))}
    </li>
  );
}

export function StreamsPane({ pkg }) {
  if (pkg.streams.length === 0) return <Empty title="No streams found" />;
  return (
    <ul className="rounded-2xl border border-line bg-card px-4 py-1">
      {pkg.streams.map((card) => (
        <Stream card={card} inputs={pkg.inputs} key={card.id} />
      ))}
    </ul>
  );
}
