// One job and the model that does it: what is known about the model, its last check, Test and Change.
import { useState } from "react";
import { clearSlot, testSlot } from "../api/models.js";
import { useNow } from "../api/time.js";
import { useAction } from "../api/useAction.js";
import { label, means } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Chip } from "../ui/Chip.jsx";
import { Card } from "../ui/Section.jsx";
import { ConsentDialog } from "./ConsentDialog.jsx";
import { LastCheck } from "./LastCheck.jsx";
import { endText } from "./modelsModel.js";
import { SlotForm } from "./SlotForm.jsx";

const NONE = "not reported";
const KEY = { true: "present", false: "missing" };

function Fact({ name, children, tone = "" }) {
  return (
    <div className="min-w-0">
      <dt className="text-[13px] text-faint">{name}</dt>
      <dd className={`break-words ${tone}`}>{children}</dd>
    </div>
  );
}

function Facts({ slot, now }) {
  const key = KEY[slot.key_present] ?? NONE;
  return (
    <>
      <p className="break-all font-mono text-[15px]">{slot.model_id}</p>
      {slot.ends_on && <p className="mt-1 text-[14px] text-warn">{endText(slot.ends_on, now)}</p>}
      <dl className="mt-3 grid gap-x-6 gap-y-3 text-[14px] sm:grid-cols-2">
        <Fact name="Address">
          <span className="break-all font-mono text-[13px]">{slot.endpoint}</span>
        </Fact>
        <Fact name="Key" tone={slot.key_present ? "" : "text-warn"}>
          {key}
          {slot.key_present === false && ". Add it on the desktop."}
        </Fact>
        <Fact name="Thinking level">{slot.thinking ?? NONE}</Fact>
        <Fact name="Maker">{slot.vendor ?? NONE}</Fact>
        <Fact name="What the service may do with pictures and words">{slot.data_terms ?? NONE}</Fact>
        <Fact name="Chosen by">{slot.chosen_by}</Fact>
      </dl>
      <div className="mt-4">
        <LastCheck check={slot.last_check} now={now} />
      </div>
    </>
  );
}

function Actions({ job, slot, robotId, locked, onChanged, onChange }) {
  const test = useAction();
  const common = useAction();
  const busy = test.busy || common.busy;
  const act = (action, request) =>
    action.run(async () => {
      await request();
      onChanged();
    });
  return (
    <div className="mt-4 grid gap-3">
      <ActionError error={test.error} onClose={test.clear} />
      <ActionError error={common.error} onClose={common.clear} />
      <div className="flex flex-wrap items-start gap-3">
        {slot && (
          <Button busy={test.busy} disabled={common.busy} onClick={() => act(test, () => testSlot(job, robotId))}>
            Test
          </Button>
        )}
        <Button disabled={busy || Boolean(locked)} onClick={onChange} title={locked ?? undefined}>
          {slot ? "Change" : "Choose a model"}
        </Button>
        {slot && robotId && (
          <Button
            busy={common.busy}
            disabled={test.busy || Boolean(locked)}
            kind="quiet"
            onClick={() => act(common, () => clearSlot(job, robotId))}
            title={locked ?? undefined}
          >
            Use the common setting
          </Button>
        )}
      </div>
      {test.busy && (
        <p className="text-[14px] text-muted" role="status">
          The fixed test steps run now. This can take minutes.
        </p>
      )}
    </div>
  );
}

export function SlotCard({ job, slot, robotId, locked, onChanged }) {
  const now = useNow(5000);
  // null, "consent" while the question about Google stands, or the slot values that the form starts with
  const [editing, setEditing] = useState(null);
  const close = () => setEditing(null);
  const asksConsent = job === "cloud_perception";
  const failed = slot?.last_check?.passed === false;

  function saved(answer) {
    close();
    onChanged(answer);
  }

  return (
    <Card
      actions={
        slot && (
          <>
            {failed && <Chip tone="danger">degraded</Chip>}
            <Chip title={means("executive:model_place", slot.runs_on)}>{label("executive:model_place", slot.runs_on)}</Chip>
          </>
        )
      }
      title={`${label("executive:model_job", job)}${robotId ? ` for ${robotId}` : ""}`}
      tone={failed ? "danger" : undefined}
    >
      <p className="mb-3 text-[14px] text-muted">{means("executive:model_job", job)}</p>
      {editing && editing !== "consent" ? (
        <SlotForm job={job} onClose={close} onSaved={saved} robotId={robotId} slot={editing} />
      ) : (
        <>
          {slot ? <Facts now={now} slot={slot} /> : <p className="font-medium">No model does this job.</p>}
          <Actions
            job={job}
            locked={locked}
            onChange={() => setEditing(asksConsent ? "consent" : (slot ?? {}))}
            onChanged={onChanged}
            robotId={robotId}
            slot={slot}
          />
        </>
      )}
      {editing === "consent" && <ConsentDialog onClose={close} onYes={(consent) => setEditing({ ...slot, consent })} />}
    </Card>
  );
}
