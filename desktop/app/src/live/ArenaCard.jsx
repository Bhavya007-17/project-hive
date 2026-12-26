// The floor check: whether the boxes and robots stand as the arena rules ask, and what to move when they do not.
import { label, margin, means, word } from "../api/words.js";
import { TONE_TEXT } from "../ui/Chip.jsx";
import { Fold } from "../ui/Fold.jsx";
import { Card } from "../ui/Section.jsx";
import { number } from "../ui/text.js";

const TONE = { proved: "live", failed: "danger", unproven: "warn" };
const HEAD = {
  proved: "The floor fits the rules",
  failed: "The floor does not fit the rules",
  unproven: "It is not shown yet that the floor fits the rules",
};

function Rule({ entry }) {
  const { rule, verdict, value, about, words } = entry;
  const unit = value !== undefined && word("executive:arena_rule", rule).margin;
  return (
    <li className="border-t border-line py-2 text-[14px] first:border-t-0">
      <p className="flex items-baseline justify-between gap-4">
        <span>{means("executive:arena_rule", rule)}</span>
        <span className={`flex-none text-[13px] font-medium ${TONE_TEXT[TONE[verdict] ?? "warn"]}`} title={means("executive:verdict", verdict)}>
          {label("executive:verdict", verdict)}
        </span>
      </p>
      {value !== undefined && <p className="text-muted">Measured {number(value, unit ? margin(unit).unit : "")}</p>}
      {about?.length > 0 && <p className="text-muted">About: {about.join(", ")}</p>}
      {words && <p className={verdict === "proved" ? "text-muted" : "text-ink"}>{words}</p>}
    </li>
  );
}

export function ArenaCard({ report }) {
  if (!report) return null;
  const { verdict, tested_in, rules } = report;
  return (
    <Card title={HEAD[verdict] ?? label("executive:verdict", verdict)} tone={verdict === "proved" ? undefined : "warn"}>
      <p className="mb-2 text-[14px] text-muted">{tested_in === "picture" ? "Checked in the drone's picture." : "Checked on the map."}</p>
      <Fold count={rules.length} open={verdict !== "proved"} title="Rules">
        <ul>
          {rules.map((entry) => (
            <Rule entry={entry} key={entry.rule} />
          ))}
        </ul>
      </Fold>
    </Card>
  );
}
