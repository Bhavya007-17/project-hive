// Re-arms one robot after a stop: a person looks at the robot, says so, and presses. Nothing moves by this.
import { useState } from "react";
import { rearm } from "../api/gateway.js";
import { useFleet, useMission } from "../api/hooks.js";
import { useName } from "../api/session.js";
import { useNow } from "../api/time.js";
import { useAction } from "../api/useAction.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Dialog } from "../ui/Dialog.jsx";
import { toast } from "../ui/Toasts.jsx";
import { isStale, noteRefusal, rearmState } from "./fleetModel.js";

const OLD = "The values are old. Wait until the fleet service answers.";

export function RearmDialog({ status, onClose }) {
  const id = status.robot_id;
  const epoch = status.latch_epoch.value;
  const { status: fleet, conn } = useFleet();
  const { state: mission } = useMission();
  const { reasons } = rearmState(status, useName());
  const now = useNow();
  const { run, busy, error, clear } = useAction();
  // The tick counts for the stop the person saw. A newer stop has another number, and the tick is gone.
  const [lookedAt, setLookedAt] = useState(null);
  const looked = lookedAt !== null && lookedAt === epoch;
  const newer = (lookedAt !== null && !looked) || error?.code === "latch_changed";

  const blocked = isStale(fleet, conn, now) ? [OLD] : reasons;
  const reason = blocked.length ? blocked.join(" ") : "Look at the robot and tick the box first.";

  const press = () =>
    run(async () => {
      try {
        await rearm(id, { latchEpoch: epoch, looked: true });
      } catch (refused) {
        if (refused.kind === "refused") noteRefusal(id, refused);
        if (refused.code === "latch_changed") setLookedAt(null);
        throw refused;
      }
      const next = mission?.state === "suspended" ? " Press Resume in the Mission tab." : "";
      toast({ text: `${id} is re-armed. It has not moved.${next}` });
      onClose();
    });

  return (
    <Dialog
      actions={
        <>
          <Button disabled={busy} onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} disabled={blocked.length > 0 || !looked} kind="primary" onClick={press} reason={reason}>
            {`Re-arm ${id}`}
          </Button>
        </>
      }
      onClose={busy ? undefined : onClose}
      title={`Re-arm ${id}`}
    >
      <div className="space-y-4">
        <p>Look at {id}. Is the space around it free?</p>
        {status.e_stop.value === "unknown" && (
          <p className="text-warn">The robot does not report its physical stop. Check it on the robot.</p>
        )}
        <label className="flex min-h-10 items-center gap-3">
          <input
            checked={looked}
            className="size-5 accent-coral"
            disabled={busy}
            onChange={(event) => {
              clear();
              setLookedAt(event.target.checked ? epoch : null);
            }}
            type="checkbox"
          />
          I looked at the robot
        </label>
        {newer && (
          <p className="text-warn" role="status">
            A newer stop came in. Look again.
          </p>
        )}
        <ActionError error={error} onClose={clear} />
      </div>
    </Dialog>
  );
}

/** Shows only while the robot is stopped. Grey with the reason when the gateway would refuse. */
export function RearmButton({ status, stale, name }) {
  const [open, setOpen] = useState(false);
  const { shown, enabled, reasons } = rearmState(status, name);
  // Somebody else re-armed the robot. The next stop must not open the dialog again by itself.
  if (!shown && open) setOpen(false);
  if (!shown) return null;
  return (
    <>
      <Button disabled={stale || !enabled} onClick={() => setOpen(true)} reason={stale ? "The values are old." : reasons.join(" ")}>
        Re-arm
      </Button>
      {open && <RearmDialog onClose={() => setOpen(false)} status={status} />}
    </>
  );
}
