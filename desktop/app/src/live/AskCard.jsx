// The Executive asks the lead: code may not repair a failure, or the lead rejected a changed plan and nothing failed.
// The answer is a message or the end of the mission.
import { useId, useState } from "react";
import { sendMessage } from "../api/exec.js";
import { useAction } from "../api/useAction.js";
import { label, means } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";
import { taskName } from "../ui/text.js";
import { pictures } from "./liveModel.js";
import { EndMissionButton } from "./SuspendedCard.jsx";
import { WhyDialog } from "./WhyDialog.jsx";

const MAX = 500; // the longest message the Executive takes

export function AskCard({ ask, missionId, disabled = false }) {
  const { run, busy, error } = useAction();
  const [words, setWords] = useState("");
  const [looking, setLooking] = useState(false);
  const fieldId = useId();
  const answer = words.trim();
  const about = [ask.robot_id, ask.task_id && taskName(ask.task_id)].filter(Boolean).join(", ");

  async function send() {
    if (await run(() => sendMessage(answer, "now"))) setWords("");
  }

  return (
    <Card title="The Executive asks" tone="warn">
      <p className="text-[15px]">{ask.words}</p>
      {about && <p className="mt-1 text-[14px] text-muted">About: {about}</p>}
      {ask.reason && (
        <>
          <p className="mt-1 text-[14px] text-muted">
            {label("executive:reason_code", ask.reason)}: {means("executive:reason_code", ask.reason)}
          </p>
          <p className="text-[14px] text-muted">{means("executive:recovery_class", ask.class)}</p>
        </>
      )}
      {ask.observation_ids?.length > 0 && (
        <div className="mt-3">
          <Button onClick={() => setLooking(true)}>Show what was seen last</Button>
        </div>
      )}
      <label className="mt-3 grid gap-1.5 text-[13px] font-medium text-muted" htmlFor={fieldId}>
        Write what you see or what to do
        <textarea className="field" id={fieldId} maxLength={MAX} onChange={(event) => setWords(event.target.value)} rows={3} value={words} />
      </label>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <Button busy={busy} disabled={disabled || !answer} kind="primary" onClick={send}>
          Send the answer
        </Button>
        <EndMissionButton disabled={disabled} />
      </div>
      {error && (
        <div className="mt-3">
          <ActionError error={error} />
        </div>
      )}
      {looking && (
        <WhyDialog
          evidence={pictures(ask.observation_ids, ask.robot_id)}
          missionId={missionId}
          onClose={() => setLooking(false)}
          title="What was seen last"
        />
      )}
    </Card>
  );
}
