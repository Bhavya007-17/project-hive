// What is missing or not sure: what it stops, and what closes it.
import { label, means } from "../api/words.js";
import { Chip } from "../ui/Chip.jsx";
import { Empty } from "../ui/Section.jsx";
import { SourceLink } from "./SourceLink.jsx";

/* "blocks" and "closed_by" are fixed words of the page, not lists, so these sentences belong to this screen. */
const CLOSES = {
  live_test: "A live test closes it.",
  person: "A person closes it.",
  robot_owner: "The robot's owner closes it.",
  glue: "A tested converter closes it.",
};
const ORDER = ["all_motion", "skills", "nothing"];

function blocks({ blocks: what, skills }) {
  if (what === "all_motion") return "Stops every motion.";
  if (what === "skills") return `Stops: ${(skills ?? []).map((skill) => label("package:skill", skill)).join(", ") || "not reported"}.`;
  if (what === "nothing") return "Stops nothing.";
  return "What it stops is not reported.";
}

const TONE = { all_motion: "danger", skills: "warn" };

export function GapsPane({ gaps, inputs }) {
  if (gaps.length === 0) return <Empty title="No open gaps" />;
  const sorted = [...gaps].sort((a, b) => ORDER.indexOf(a.blocks) - ORDER.indexOf(b.blocks));
  return (
    <ul className="rounded-2xl border border-line bg-card px-4 py-1">
      {sorted.map((gap) => (
        <li className="border-t border-line py-3 first:border-t-0" id={`about-${gap.id}`} key={gap.id} tabIndex={-1}>
          <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
            <p className="min-w-0 flex-1 basis-60">{gap.text}</p>
            <Chip title={means("package:gap_kind", gap.kind)} tone={TONE[gap.blocks] ?? "muted"}>
              {label("package:gap_kind", gap.kind)}
            </Chip>
          </div>
          <p className="mt-1 text-[14px] text-muted">
            {blocks(gap)} {CLOSES[gap.closed_by] ?? "What closes it is not reported."}
          </p>
          <p className="mt-1 break-words text-[13px] text-faint">About: {gap.about}</p>
          {gap.hint && <p className="mt-1 text-[13px] text-muted">Hint, not a source: {gap.hint}</p>}
          {gap.source && <SourceLink inputs={inputs} source={gap.source} />}
        </li>
      ))}
    </ul>
  );
}
