// Everything known about one thing: each fact with its state and who saw it, the picture behind it, and a way to ask for a view.
import { useState } from "react";
import { means } from "../api/words.js";
import { WhyDialog } from "../live/WhyDialog.jsx";
import { Button } from "../ui/Button.jsx";
import { Chip } from "../ui/Chip.jsx";
import { Card } from "../ui/Section.jsx";
import { ago, number } from "../ui/text.js";
import { factRows, seenBy, sourceWords, statusLook } from "./worldText.js";

function Fact({ row, now, onWhy }) {
  const { name, value, fact } = row;
  const look = statusLook(fact.state);
  const age = ago(fact.capturedAt, now);
  return (
    <li className="border-t border-line py-3 first:border-t-0 first:pt-0">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="min-w-0 break-words text-[14px]">
          <span className="text-muted">{name}: </span>
          <span className="font-semibold">{value}</span>
        </p>
        <Chip dot tone={look.tone}>
          {look.word}
        </Chip>
      </div>
      {fact.state && <p className="mt-1 text-[13px] text-muted">{means("perception:belief_state", fact.state)}</p>}
      <p className="mt-1 break-words text-[13px] text-faint">
        {sourceWords(fact)}
        {age && ` (${age})`}
      </p>
      {Number.isFinite(fact.score) && <p className="mt-0.5 text-[13px] text-faint">filter score {number(fact.score)}, not a probability</p>}
      {onWhy && (
        <button aria-label={`Why? ${name}`} className="mt-1 text-[13px] font-medium text-ink underline" onClick={onWhy} type="button">
          Why?
        </button>
      )}
    </li>
  );
}

/* A belief whose observation did not reach this window has no stream here. Whether it has a picture shows only when it is asked for. */
const evidenceOf = (fact) => ({
  observationId: fact.observationId,
  robotId: fact.observer ?? seenBy(fact) ?? undefined,
  sensor: fact.stream ?? undefined,
  capturedAt: fact.capturedAt,
  hasPicture: fact.hasPicture || !fact.stream,
});

/** missionId: the pictures lie in the folder of a mission. onAskView left out: the thing has no name to ask for. */
export function ObjectCard({ thing, now, missionId, onAskView }) {
  const [why, setWhy] = useState(null);
  const rows = factRows(thing);
  return (
    <Card title={thing.name}>
      {rows.length === 0 && <p className="text-[14px] text-muted">Nothing is reported about it.</p>}
      <ul>
        {rows.map((row) => (
          <Fact key={row.key} now={now} onWhy={missionId && row.fact.observationId ? () => setWhy(row) : null} row={row} />
        ))}
      </ul>
      {onAskView && (
        <div className="mt-3">
          <Button onClick={onAskView}>Ask for a view</Button>
        </div>
      )}
      {why && (
        <WhyDialog evidence={[evidenceOf(why.fact)]} missionId={missionId} onClose={() => setWhy(null)} title={`${thing.name}: ${why.name}`} />
      )}
    </Card>
  );
}
