// The proof of one task, check by check: the verdict, what was measured, who saw it and when. A proof that holds is folded.
import { label, means } from "../api/words.js";
import { checkWords } from "../mission/planText.js";
import { TONE_TEXT } from "../ui/Chip.jsx";
import { Fold } from "../ui/Fold.jsx";
import { ago, degrees, duration, number } from "../ui/text.js";
import { proofEvidence } from "./liveModel.js";

const VERDICT_TONE = { proved: "live", failed: "danger", unproven: "warn" };

function Verdict({ value, className = "" }) {
  const words = value === "unproven" ? "Unproven, not shown yet" : label("executive:verdict", value);
  return (
    <span className={`font-medium ${TONE_TEXT[VERDICT_TONE[value] ?? "warn"]} ${className}`} title={means("executive:verdict", value)}>
      {words}
    </span>
  );
}

/* A drive or a grasp is over in seconds, so short distances in time keep one decimal. */
const gap = (seconds) => (seconds < 60 ? number(seconds, "s", 1) : duration(seconds));

/* The pages count angles in radians, the app shows degrees. */
function measured(value, unit) {
  if (unit === "rad") return degrees(value);
  return unit === "rad/s" ? `${degrees(value)}/s` : number(value, unit, 3);
}

function seenWords(evidence, entry, now) {
  const { fresh } = entry.check;
  const after = evidence.captured_at - entry.anchor_at;
  const event = fresh?.after ? label("executive:anchor", fresh.after).toLowerCase() : "the event";
  const when = `${gap(Math.abs(after))} ${after < 0 ? "before" : "after"} ${event}`;
  return `${evidence.robot_id}, ${evidence.sensor.replaceAll("_", " ")}, ${when} (${ago(evidence.captured_at, now)})`;
}

function Check({ entry, now }) {
  const { check, verdict, evidence, value, limit, unit, words } = entry;
  return (
    <li className="py-1">
      <p className="flex flex-wrap items-baseline gap-x-2">
        <span className="text-ink">{checkWords(check)}</span>
        <Verdict value={verdict} />
      </p>
      {words && <p className="text-muted">{words}</p>}
      {value !== undefined && (
        <p className="text-muted">
          Measured {measured(value, unit)}
          {limit !== undefined && `, limit ${measured(limit, unit)}`}
        </p>
      )}
      {evidence.map((item, i) => (
        <p className="text-faint" key={i}>
          {seenWords(item, entry, now)}
        </p>
      ))}
    </li>
  );
}

export function ProofLine({ proof, now, onWhy }) {
  if (!proof) return null;
  const evidence = proofEvidence(proof);
  return (
    <div className="mt-2 border-l-2 border-line pl-3 text-[13px] leading-snug" data-testid="proof" data-verdict={proof.verdict}>
      <p className="flex items-center gap-3">
        <span className="text-muted">
          Proof: <Verdict value={proof.verdict} />
        </span>
        {onWhy && evidence.length > 0 && (
          <button className="font-medium text-coral underline-offset-4 hover:underline" onClick={() => onWhy(evidence)} type="button">
            Why?
          </button>
        )}
      </p>
      <Fold count={proof.checks.length} key={proof.verdict} open={proof.verdict !== "proved"} title="Checks">
        <ul>
          {proof.checks.map((entry, i) => (
            <Check entry={entry} key={i} now={now} />
          ))}
        </ul>
      </Fold>
      {proof.objection && (
        <p className="py-1 text-warn">
          The judge model {proof.objection.model} objects: {proof.objection.words}
        </p>
      )}
    </div>
  );
}
