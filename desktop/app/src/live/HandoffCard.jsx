// The loading of the mule as one sequence, who holds the deck, and the buttons that free a right nobody can give back.
import { useState } from "react";
import { releaseDeck, releaseMotion } from "../api/exec.js";
import { useAction } from "../api/useAction.js";
import { label } from "../api/words.js";
import { deckStuck } from "../shell/waitingItems.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { TONE_TEXT } from "../ui/Chip.jsx";
import { Dialog } from "../ui/Dialog.jsx";
import { Card } from "../ui/Section.jsx";
import { taskName } from "../ui/text.js";
import { holderDone } from "./liveModel.js";

const STEP_TONE = { running: "coral", done: "live", failed: "danger", waiting: "faint", skipped: "faint" };
const grantOf = (grants, resource) => (grants ?? []).find((grant) => grant.resource === resource) ?? null;

export function DeckLine({ mission }) {
  const grant = grantOf(mission.grants, "mule_deck");
  if (!grant) return <p className="mt-2 text-[14px] text-muted">Nobody holds the deck.</p>;
  return (
    <p className="mt-2 text-[14px] text-muted">
      {grant.robot_id} holds the deck.
      {deckStuck(mission) && <span className="font-medium text-warn"> It is stuck: needs a person.</span>}
    </p>
  );
}

/* One button with its question before it, because a freed right lets another robot move. */
function Release({ name, title, words, send, disabled }) {
  const [asking, setAsking] = useState(false);
  const { run, busy, error } = useAction();
  async function release() {
    await run(send);
    setAsking(false);
  }
  return (
    <div className="mt-3 space-y-3">
      <Button disabled={disabled} onClick={() => setAsking(true)}>
        {name}
      </Button>
      <ActionError error={error} />
      {asking && (
        <Dialog
          actions={
            <>
              <Button disabled={busy} kind="quiet" onClick={() => setAsking(false)}>
                Back
              </Button>
              <Button busy={busy} disabled={disabled} kind="danger" onClick={release}>
                Yes, release it
              </Button>
            </>
          }
          title={title}
          tone="warn"
        >
          <p>{words}</p>
        </Dialog>
      )}
    </div>
  );
}

/* tasks: the rows of deckHandoff(), or an empty list when only a right has to be freed. */
export function HandoffCard({ tasks = [], grants, mission, disabled = false }) {
  const deck = grantOf(grants, "mule_deck");
  const motion = mission?.state === "suspended" ? grantOf(grants, "motion") : null;
  return (
    <Card title={tasks.length > 0 ? "Loading the mule" : "Rights that are still held"}>
      {tasks.length > 0 && (
        <ol className="flex flex-col gap-2 sm:flex-row">
          {tasks.map(({ task, line }) => (
            <li className="min-w-0 flex-1 text-[14px]" key={task.task_id}>
              <p className={`font-medium ${TONE_TEXT[STEP_TONE[line?.state] ?? "warn"]}`}>
                {taskName(task.task_id)} {label("executive:task_state", line?.state).toLowerCase()}
              </p>
              <p className="text-muted">
                {task.robot_id ?? "A person"}: {task.words}
              </p>
            </li>
          ))}
        </ol>
      )}
      {(deck || tasks.length > 0) && <DeckLine mission={{ ...mission, grants }} />}
      {deck && holderDone(deck, mission?.tasks) && (
        <Release
          disabled={disabled}
          name="Release the deck"
          send={releaseDeck}
          title="Release the deck?"
          words={`Only when ${deck.robot_id} is still and nothing hangs in the gripper.`}
        />
      )}
      {motion && (
        <>
          <p className="mt-2 text-[14px] text-muted">{motion.robot_id} still holds the right to move.</p>
          <Release
            disabled={disabled}
            name="Release the right to move"
            send={releaseMotion}
            title="Release the right to move?"
            words={`Is ${motion.robot_id} really off and standing still?`}
          />
        </>
      )}
    </Card>
  );
}
