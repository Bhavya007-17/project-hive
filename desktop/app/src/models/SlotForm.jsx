// The form that picks a model for one job. The Executive tests the choice before it saves it. No key is typed here.
import { useId, useState } from "react";
import { saveSlot } from "../api/models.js";
import { requireName } from "../api/session.js";
import { useAction } from "../api/useAction.js";
import { label } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { candidatesFor, formFrom, formProblem, mayRunOnDesktop, placesFor, slotBody, withCandidate } from "./modelsModel.js";

function Field({ name, hint, children }) {
  const id = useId();
  return (
    <div className="grid content-start gap-1.5">
      <label className="text-[13px] font-medium text-muted" htmlFor={id}>
        {name}
      </label>
      {children({ id, "aria-describedby": hint ? `${id}-hint` : undefined })}
      {hint && (
        <p className="text-[13px] text-faint" id={`${id}-hint`}>
          {hint}
        </p>
      )}
    </div>
  );
}

const PLAIN = { autoCapitalize: "off", autoComplete: "off", spellCheck: false };

export function SlotForm({ job, slot, robotId, onSaved, onClose }) {
  const [form, setForm] = useState(() => formFrom(job, slot, robotId));
  const { run, busy, error, clear } = useAction();
  const problem = formProblem(form);
  const another = Boolean(slot?.model_id) && form.model_id.trim() !== slot.model_id;

  const text = (field, maxLength, more = {}) => ({
    className: "field",
    disabled: busy,
    maxLength,
    onChange: (event) => setForm((old) => ({ ...old, [field]: event.target.value })),
    value: form[field],
    ...more,
  });

  function save(event) {
    event.preventDefault();
    if (problem) return;
    run(async () => {
      const name = await requireName();
      onSaved(await saveSlot(slotBody(form, name)));
    });
  }

  return (
    <form
      aria-label={`Model for ${label("executive:model_job", job)}${robotId ? ` of ${robotId}` : ""}`}
      className="grid gap-4"
      noValidate
      onSubmit={save}
    >
      {candidatesFor(job).length > 0 && (
        <div aria-label="Candidates" className="flex flex-wrap items-center gap-2" role="group">
          <span className="text-[13px] text-muted">Fill in a candidate:</span>
          {candidatesFor(job).map((candidate) => (
            <Button disabled={busy} key={candidate.model} onClick={() => setForm((old) => withCandidate(old, candidate))}>
              {candidate.model}
            </Button>
          ))}
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field hint="Exactly as the service lists it." name="Model">
          {(aria) => <input {...aria} {...PLAIN} {...text("model_id", 120, { className: "field font-mono" })} />}
        </Field>
        <Field hint="The key for it is added on the desktop, never here." name="Address of the service">
          {(aria) => <input {...aria} {...PLAIN} {...text("endpoint", 200, { className: "field font-mono" })} type="url" />}
        </Field>
        <Field hint={mayRunOnDesktop(job) ? undefined : "Agent models stay off the desktop's graphics card."} name="Where it runs">
          {(aria) => (
            <select {...aria} {...text("runs_on")}>
              <option value="">Pick a place</option>
              {placesFor(job).map((place) => (
                <option key={place} value={place}>
                  {label("executive:model_place", place)}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field hint="In the word of the service. Leave it empty when there is none." name="Thinking level">
          {(aria) => <input {...aria} {...PLAIN} {...text("thinking", 30)} />}
        </Field>
        <Field name="Maker of the model">{(aria) => <input {...aria} {...text("vendor", 60)} />}</Field>
        <Field hint="Only when the maker has named a last day." name="Last day of the model">
          {(aria) => <input {...aria} {...text("ends_on")} type="date" />}
        </Field>
      </div>
      <Field name="What the service may do with pictures and words">
        {(aria) => <textarea {...aria} {...text("data_terms", 300, { className: "field" })} rows={2} />}
      </Field>
      {another && <p className="text-[14px] text-warn">This is another model. Check the other fields too.</p>}
      <ActionError error={error} onClose={clear} />
      <div className="flex flex-wrap items-start gap-3">
        <Button busy={busy} disabled={Boolean(problem)} kind="primary" reason={problem} type="submit">
          Test and save
        </Button>
        <Button disabled={busy} kind="quiet" onClick={onClose}>
          Cancel
        </Button>
      </div>
      <p className="text-[14px] text-muted" role="status">
        {busy
          ? "The fixed test steps run now. This can take minutes. Stay on this page."
          : "Hive tests the model first and keeps the old one when the test fails."}
      </p>
    </form>
  );
}
