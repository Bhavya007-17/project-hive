// A step that only a person can do: Done, or "Can't" with a reason. Used by missions and by calibration.
import { useId, useState } from "react";
import { ActionError } from "./ActionError.jsx";
import { Button } from "./Button.jsx";
import { Card } from "./Section.jsx";

const MAX = 300;

export function PersonStep({ title, words, about = [], hint, onDone, onCannot, busy, error, disabled, reason, children }) {
  const [asking, setAsking] = useState(false);
  const [why, setWhy] = useState("");
  const fieldId = useId();
  const clean = why.trim();

  return (
    <Card title={title} tone="coral">
      {words && <p className="text-[15px]">{words}</p>}
      {about.length > 0 && (
        <ul className="mt-2 space-y-0.5 text-[14px] text-muted">
          {about.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      )}
      {hint && <p className="mt-2 text-[14px] text-faint">{hint}</p>}
      {children}
      {asking && (
        <div className="mt-3">
          <label className="grid gap-1.5 text-[13px] font-medium text-muted" htmlFor={fieldId}>
            What stopped you?
            <textarea
              className="field"
              id={fieldId}
              maxLength={MAX}
              onChange={(event) => setWhy(event.target.value)}
              required
              rows={3}
              value={why}
            />
          </label>
        </div>
      )}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        {asking ? (
          <>
            <Button busy={busy} disabled={clean.length === 0} kind="primary" onClick={() => onCannot(clean)} reason="Say what stopped you.">
              Send
            </Button>
            <Button disabled={busy} kind="quiet" onClick={() => setAsking(false)}>
              Back
            </Button>
          </>
        ) : (
          <>
            <Button busy={busy} disabled={disabled} kind="primary" onClick={() => onDone()} reason={reason}>
              Done
            </Button>
            <Button disabled={busy || disabled} kind="secondary" onClick={() => setAsking(true)}>
              Can't
            </Button>
          </>
        )}
      </div>
      {error && (
        <div className="mt-3">
          <ActionError error={error} />
        </div>
      )}
    </Card>
  );
}
