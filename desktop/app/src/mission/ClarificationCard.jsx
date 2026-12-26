// One question about the goal: up to four choices to click, or an answer to type.
import { useState } from "react";
import { useAction } from "../api/useAction.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";

const LAST_ROUND = 3;
const MAX_WORDS = 300;

/** onAnswer(words) -> Promise. The card stays until the mission state has no question any more. */
export function ClarificationCard({ question, onAnswer, disabled = false }) {
  const [words, setWords] = useState("");
  const [sent, setSent] = useState(false);
  const { run, busy, error, clear } = useAction();
  const off = disabled || busy || sent;
  const typed = words.trim();

  const answer = (text) =>
    run(async () => {
      await onAnswer(text);
      setSent(true);
    });

  function submit(event) {
    event.preventDefault();
    if (typed && !off) answer(typed);
  }

  return (
    <Card title="Hive has a question" tone="warn">
      <p className="break-words text-[15px] leading-relaxed">{question.words}</p>
      {question.round >= LAST_ROUND && (
        <p className="mt-1 text-[14px] text-warn">This is the last question. Without a clear goal the mission ends.</p>
      )}
      {question.choices.length > 0 && (
        <div aria-label="Choices" className="mt-3 flex flex-wrap gap-2" role="group">
          {question.choices.map((choice, i) => (
            <Button className="max-w-full whitespace-normal" disabled={off} key={`${i}:${choice}`} onClick={() => answer(choice)}>
              {choice}
            </Button>
          ))}
        </div>
      )}
      <form className="mt-3 flex flex-wrap gap-2" onSubmit={submit}>
        <label className="min-w-0 flex-1 basis-52">
          <span className="sr-only">Your answer</span>
          <input
            className="field"
            disabled={off}
            maxLength={MAX_WORDS}
            onChange={(event) => setWords(event.target.value)}
            placeholder={question.choices.length > 0 ? "Or type your answer" : "Type your answer"}
            value={words}
          />
        </label>
        <Button busy={busy} disabled={off || !typed} kind="primary" onClick={() => answer(typed)}>
          Send answer
        </Button>
      </form>
      {sent && (
        <p className="mt-2 text-[14px] text-muted" role="status">
          Answer sent.
        </p>
      )}
      <div className="mt-3 empty:hidden">
        <ActionError error={error} onClose={clear} />
      </div>
    </Card>
  );
}
