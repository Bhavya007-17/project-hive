// The decision on a plan: the dial, the name of the watcher, and Approve, Change or Reject.
import { useState } from "react";
import { useAction } from "../api/useAction.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { EnvelopeDial, startAllow } from "./EnvelopeDial.jsx";

const MAX_NAME = 60;
const MAX_WORDS = 500;

function WordsForm({ title, hint, action, kind, required, busy, disabled, onSend, onBack }) {
  const [words, setWords] = useState("");
  const typed = words.trim();
  return (
    <div className="space-y-2">
      <label className="block text-[14px] font-semibold">
        {title}
        <textarea
          className="field mt-1 block font-normal"
          maxLength={MAX_WORDS}
          onChange={(event) => setWords(event.target.value)}
          rows={3}
          value={words}
        />
      </label>
      {hint && <p className="text-[14px] text-warn">{hint}</p>}
      <div className="flex flex-wrap gap-2">
        <Button busy={busy} disabled={disabled || (required && !typed)} kind={kind} onClick={() => onSend(typed || undefined)}>
          {action}
        </Button>
        <Button disabled={busy} kind="quiet" onClick={onBack}>
          Back
        </Button>
      </div>
    </div>
  );
}

/**
 * onApprove({ allow, watcherName }), onEdit(words) and onReject(words?) give a Promise.
 * ends: rejecting this plan ends the mission, because no earlier plan was approved.
 */
export function ApprovalForm({ plan, mission, hoverLeft, onApprove, onEdit, onReject, disabled = false, ends = plan.plan_version === 1 }) {
  const [allow, setAllow] = useState(startAllow);
  const [watcher, setWatcher] = useState("");
  const [mode, setMode] = useState("approve");
  const [sent, setSent] = useState(false);
  const { run, busy, error, clear } = useAction();
  const watcherName = watcher.trim();
  const old = error?.code === "plan_changed";
  const off = disabled || busy;

  const decide = (fn) =>
    run(async () => {
      await fn();
      setSent(true);
    });

  function show(next) {
    clear();
    setMode(next);
  }

  if (sent) {
    return (
      <p className="text-[14px] text-muted" role="status">
        Your decision is sent.
      </p>
    );
  }

  return (
    <div className="space-y-4">
      {Number.isFinite(hoverLeft) && (
        <p className="text-[14px] text-warn">
          The drone can hover for {Math.max(0, Math.round(hoverLeft))} s more. Then it flies back and lands.
        </p>
      )}

      {!old && mode === "approve" && (
        <>
          <EnvelopeDial
            budgets={ends ? undefined : mission?.budgets_left}
            disabled={off}
            onChange={setAllow}
            value={allow}
          />
          <label className="block text-[14px] font-semibold">
            Who stands at the physical stop?
            <input
              autoComplete="off"
              className="field mt-1 block max-w-xs font-normal"
              disabled={off}
              maxLength={MAX_NAME}
              onChange={(event) => setWatcher(event.target.value)}
              placeholder="First name"
              value={watcher}
            />
          </label>
          <div className="flex flex-wrap items-start gap-2">
            <Button
              busy={busy}
              disabled={disabled || !watcherName}
              kind="primary"
              onClick={() => decide(() => onApprove({ allow, watcherName }))}
              reason={disabled ? undefined : "Name the person at the physical stop first."}
            >
              Approve plan
            </Button>
            <Button disabled={off} onClick={() => show("edit")}>
              Change plan
            </Button>
            <Button disabled={off} kind="quiet" onClick={() => show("reject")}>
              Reject plan
            </Button>
          </div>
        </>
      )}

      {!old && mode === "edit" && (
        <WordsForm
          action="Send change"
          busy={busy}
          disabled={disabled}
          key="edit"
          kind="primary"
          onBack={() => show("approve")}
          onSend={(words) => decide(() => onEdit(words))}
          required
          title="What should be different?"
        />
      )}

      {!old && mode === "reject" && (
        <WordsForm
          action="Reject plan"
          busy={busy}
          disabled={disabled}
          hint={ends ? "This ends the mission." : "The work waits until you write a message."}
          key="reject"
          kind="danger"
          onBack={() => show("approve")}
          onSend={(words) => decide(() => onReject(words))}
          title="Why? You can leave this empty."
        />
      )}

      <ActionError error={error} onClose={old ? undefined : clear} />
      {old && <p className="text-[14px] text-muted">The new plan comes as a new card.</p>}
    </div>
  );
}
