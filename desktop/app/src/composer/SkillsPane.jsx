// What the robot can do, where each skill stands, and what blocks it.
import { label, means } from "../api/words.js";
import { Chip } from "../ui/Chip.jsx";
import { Fold } from "../ui/Fold.jsx";
import { Card, Empty } from "../ui/Section.jsx";

const TONE = { tested: "live", granted_pending_test: "muted", blocked: "warn", paused: "warn", taken_away: "danger" };

function Skill({ card, gaps }) {
  const stopped = gaps.filter((gap) => gap.blocks === "skills" && gap.skills?.includes(card.skill));
  return (
    <li className="border-t border-line py-3 first:border-t-0">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h4 className="font-semibold" title={means("package:skill", card.skill)}>
          {label("package:skill", card.skill)}
        </h4>
        <Chip title={means("package:skill_state", card.state)} tone={TONE[card.state] ?? "warn"}>
          {label("package:skill_state", card.state)}
        </Chip>
      </div>
      <p className="mt-1 text-[14px] text-muted">{card.description}</p>
      {stopped.map((gap) => (
        <p className="mt-1 text-[14px] text-warn" key={gap.id}>
          Blocked: {gap.text}
        </p>
      ))}
    </li>
  );
}

export function SkillsPane({ pkg }) {
  const stopsAll = pkg.gaps.filter((gap) => gap.blocks === "all_motion");
  return (
    <div className="space-y-4">
      {stopsAll.map((gap) => (
        <p className="rounded-2xl border border-danger/60 bg-card px-4 py-3 text-[14px]" key={gap.id}>
          No motion at all: {gap.text}
        </p>
      ))}
      {pkg.skills.length === 0 ? (
        <Empty title="No skills found" />
      ) : (
        <ul className="rounded-2xl border border-line bg-card px-4 py-1">
          {pkg.skills.map((card) => (
            <Skill card={card} gaps={pkg.gaps} key={card.skill} />
          ))}
        </ul>
      )}
      {pkg.cannot.length > 0 && (
        <Card title="What this body can never do">
          <ul className="list-disc space-y-1 pl-5 text-[14px] text-muted">
            {pkg.cannot.map((text) => (
              <li key={text}>{text}</li>
            ))}
          </ul>
        </Card>
      )}
      {pkg.body_prompt && (
        <div id="about-body_prompt" tabIndex={-1}>
          <Fold open title="What the agent is told about its body">
            <p className="whitespace-pre-wrap break-words rounded-2xl border border-line bg-card p-4 text-[14px]">{pkg.body_prompt}</p>
          </Fold>
        </div>
      )}
    </div>
  );
}
