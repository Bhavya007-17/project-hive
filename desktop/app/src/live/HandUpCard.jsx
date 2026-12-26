// A robot asks: what it tried, what it knows and what is missing, with the answers this kind of question allows.
import { useId, useState } from "react";
import { answerHandUp } from "../api/exec.js";
import { useAction } from "../api/useAction.js";
import { label, means } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";
import { duration } from "../ui/text.js";
import { DeckLine } from "./HandoffCard.jsx";
import { pictures } from "./liveModel.js";
import { WhyDialog } from "./WhyDialog.jsx";

const MAX = 300;
const NO_ANSWER = {
  awaiting_grant: "Hive answers this one: it waits for the deck.",
  failed: "It gave up. The Executive decides what is next.",
};

function Lines({ title, items }) {
  if (!items?.length) return null;
  return (
    <div className="mt-2 text-[14px]">
      <p className="font-medium text-muted">{title}</p>
      <ul className="list-disc pl-5">
        {items.map((words, i) => (
          <li key={i}>{words}</li>
        ))}
      </ul>
    </div>
  );
}

function Tried({ tried, onPictures }) {
  if (tried.length === 0) return null;
  return (
    <div className="mt-2 text-[14px]">
      <p className="font-medium text-muted">What it tried</p>
      <ul className="list-disc pl-5">
        {tried.map(({ approach, reason, observation_ids }, i) => (
          <li key={i}>
            {approach}: <span title={means("executive:reason_code", reason)}>{label("executive:reason_code", reason).toLowerCase()}</span>
            {observation_ids?.length > 0 && (
              <button
                aria-label={`Pictures of: ${approach}`}
                className="ml-2 font-medium text-coral underline-offset-4 hover:underline"
                onClick={() => onPictures(approach, observation_ids)}
                type="button"
              >
                Pictures
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Answer({ kind, busy, disabled, onAnswer }) {
  const [words, setWords] = useState("");
  const [tries, setTries] = useState(1);
  const fieldId = useId();
  const fact = words.trim();
  const giveUp = (
    <Button disabled={busy || disabled} onClick={() => onAnswer({ kind: "give_up" })}>
      Give up
    </Button>
  );
  if (kind === "retriable") {
    return (
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-[14px] text-muted" htmlFor={fieldId}>
          Extra tries
          <select className="field w-auto" id={fieldId} onChange={(event) => setTries(Number(event.target.value))} value={tries}>
            {[1, 2, 3].map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>
        <Button busy={busy} disabled={disabled} kind="primary" onClick={() => onAnswer({ kind: "retry", extraTries: tries })}>
          Try again
        </Button>
        {giveUp}
      </div>
    );
  }
  return (
    <div className="mt-4">
      <label className="grid gap-1.5 text-[13px] font-medium text-muted" htmlFor={fieldId}>
        Tell it the missing fact
        <textarea className="field" id={fieldId} maxLength={MAX} onChange={(event) => setWords(event.target.value)} rows={2} value={words} />
      </label>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button busy={busy} disabled={disabled || !fact} kind="primary" onClick={() => onAnswer({ kind: "clarify", words: fact })}>
          Send the fact
        </Button>
        {giveUp}
      </div>
    </div>
  );
}

/* since: when the robot asked, from the log; left out when the log has no row for it. */
export function HandUpCard({ item, missionId, now, since, mission, disabled = false }) {
  const { run, busy, error } = useAction();
  const [shown, setShown] = useState(null);
  const { attempt_id, robot_id, hand_up } = item;
  const { kind, question, about, known, missing, suggestion } = hand_up;
  const takesAnswer = kind === "retriable" || kind === "unsure";

  return (
    <Card title={`${robot_id} asks`} tone="coral">
      <p className="text-[15px]">{hand_up.words}</p>
      {since !== undefined && <p className="mt-1 text-[13px] text-faint">It has waited for {duration(Math.max(0, now - since))}.</p>}
      {question && <p className="mt-1 text-[14px] text-muted">{means("executive:question_kind", question)}</p>}
      {about?.length > 0 && <p className="mt-1 text-[14px] text-muted">About: {about.join(", ")}</p>}
      <Tried onPictures={(approach, ids) => setShown({ title: approach, evidence: pictures(ids, robot_id) })} tried={hand_up.tried} />
      <Lines items={known} title="What it knows" />
      <Lines items={missing} title="What it could not tell" />
      {suggestion && <p className="mt-2 text-[14px]">It suggests: {suggestion}</p>}
      {hand_up.irreversible_next && <p className="mt-2 text-[14px] font-medium text-warn">The next step cannot be undone.</p>}
      {takesAnswer && <Answer busy={busy} disabled={disabled} kind={kind} onAnswer={(answer) => run(() => answerHandUp(attempt_id, answer))} />}
      {NO_ANSWER[kind] && <p className="mt-3 text-[14px] text-muted">{NO_ANSWER[kind]}</p>}
      {kind === "awaiting_grant" && mission && <DeckLine mission={mission} />}
      {error && (
        <div className="mt-3">
          <ActionError error={error} />
        </div>
      )}
      {shown && <WhyDialog evidence={shown.evidence} missionId={missionId} onClose={() => setShown(null)} title={shown.title} />}
    </Card>
  );
}
