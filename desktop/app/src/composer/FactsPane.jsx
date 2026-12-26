// Every fact of a robot, by part, with how sure it is and where it was read.
import { label, means, word } from "../api/words.js";
import { Chip } from "../ui/Chip.jsx";
import { Empty } from "../ui/Section.jsx";
import { SourceLink } from "./SourceLink.jsx";
import { factText, factTone, isHiddenName } from "./reviewModel.js";

function byPart(facts) {
  const parts = new Map();
  for (const fact of facts) {
    const part = fact.id.split(".")[0];
    parts.set(part, [...(parts.get(part) ?? []), fact]);
  }
  return [...parts];
}

function Fact({ fact, inputs }) {
  const { known, means: about } = word("package:fact_kind", fact.kind);
  const hidden = isHiddenName(fact.id);
  // The lines around a secret stay away from the screen, even though the Composer has cleaned them.
  const sources = hidden ? fact.sources.map(({ quote: _quote, ...rest }) => rest) : fact.sources;
  return (
    <li className="border-t border-line py-3 first:border-t-0" id={`about-${fact.id}`} tabIndex={-1}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <p className="min-w-0 break-words font-mono text-[14px]" title={known ? about : undefined}>
          {fact.id}
        </p>
        <Chip title={means("package:fact_status", fact.status)} tone={factTone(fact.status)}>
          {label("package:fact_status", fact.status)}
        </Chip>
      </div>
      <p className="mt-1 break-words text-[16px]">{factText(fact)}</p>
      <div className="mt-1 space-y-1">
        {sources.map((source, i) => (
          <SourceLink inputs={inputs} key={i} source={source} />
        ))}
        {sources.length === 0 && !fact.derived_from && <p className="text-[13px] text-muted">No source yet.</p>}
        {fact.derived_from && (
          <p className="break-words text-[13px] text-muted">
            Worked out by the rule {fact.derived_from.rule} from {fact.derived_from.facts.join(", ")}.
          </p>
        )}
        {fact.hint && !hidden && <p className="text-[13px] text-muted">Hint, not a source: {fact.hint}</p>}
      </div>
    </li>
  );
}

export function FactsPane({ pkg }) {
  if (pkg.facts.length === 0) return <Empty title="No facts yet" />;
  return (
    <div className="space-y-4">
      {byPart(pkg.facts).map(([part, facts]) => (
        <section className="rounded-2xl border border-line bg-card px-4 py-3" key={part}>
          <h4 className="text-[16px] font-semibold">{label("package:part_kind", part)}</h4>
          <ul className="mt-1">
            {facts.map((fact) => (
              <Fact fact={fact} inputs={pkg.inputs} key={fact.id} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
