// The limits table. During a review a person may state a margin, which can only make a limit stricter.
import { useId, useState } from "react";
import { useName } from "../api/session.js";
import { label, means } from "../api/words.js";
import { Button } from "../ui/Button.jsx";
import { Chip } from "../ui/Chip.jsx";
import { Empty } from "../ui/Section.jsx";
import { SourceLink } from "./SourceLink.jsx";
import { factTone, limitText, marginProblem, quantityText, takesMargin, typedUnit, typedValue } from "./reviewModel.js";

function MarginForm({ limit, onSave, onCancel }) {
  const id = useId();
  const name = useName();
  const [typed, setTyped] = useState("");
  const [says, setSays] = useState("");
  const [problem, setProblem] = useState(null);

  function save(event) {
    event.preventDefault();
    const margin = { limit_id: limit.id, value: typedValue(typed, limit.unit), unit: limit.unit, says: says.trim() };
    const wrong = marginProblem(limit, margin);
    setProblem(wrong);
    if (!wrong) onSave(margin);
  }

  return (
    <form className="mt-3 space-y-3 rounded-xl border border-line-strong p-3" onSubmit={save}>
      <div>
        <label className="block text-[14px] font-medium" htmlFor={`${id}-value`}>
          Stricter value in {typedUnit(limit.unit) || "a share from 0 to 1"}
        </label>
        <input
          className="field mt-1 w-40 px-3"
          id={`${id}-value`}
          inputMode="decimal"
          onChange={(event) => setTyped(event.target.value)}
          value={typed}
        />
      </div>
      <div>
        <label className="block text-[14px] font-medium" htmlFor={`${id}-says`}>
          Why
        </label>
        <input
          className="field mt-1 w-full px-3"
          id={`${id}-says`}
          maxLength={300}
          onChange={(event) => setSays(event.target.value)}
          value={says}
        />
      </div>
      {problem && (
        <p className="text-[14px] text-danger" role="alert">
          {problem}
        </p>
      )}
      <p className="text-[13px] text-muted">{name ? `It is signed with your name, ${name}.` : "It is signed with your name."}</p>
      <div className="flex flex-wrap gap-2">
        <Button type="submit">Add this margin</Button>
        <Button kind="quiet" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Limit({ limit, margin, onMargin, inputs }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="border-t border-line py-3 first:border-t-0" id={`about-${limit.id}`} tabIndex={-1}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h4 className="font-semibold" title={means("package:limit_quantity", limit.quantity)}>
          {label("package:limit_quantity", limit.quantity)}
          <span className="ml-2 font-mono text-[13px] font-normal text-faint">{limit.id}</span>
        </h4>
        <Chip title={means("package:fact_status", limit.status)} tone={factTone(limit.status)}>
          {label("package:fact_status", limit.status)}
        </Chip>
      </div>
      <p className="mt-1 text-[16px]">{limitText(limit)}</p>
      <p className="text-[14px] text-muted">
        {limit.applies_to}
        {limit.skills && `, only for ${limit.skills.map((skill) => label("package:skill", skill)).join(", ")}`}
        {limit.calibrated ? ". A test measured it." : ". No test has measured it."}
      </p>
      <SourceLink inputs={inputs} source={limit.source} />
      {margin && (
        <div className="mt-2 flex flex-wrap items-center gap-3 text-[14px]">
          <p className="min-w-0 break-words text-warn">
            Your margin, not sent yet: {quantityText(margin.value, margin.unit)}. {margin.says}
          </p>
          <Button kind="quiet" onClick={() => onMargin(limit.id, null)}>
            Remove margin
          </Button>
        </div>
      )}
      {onMargin && !margin && !open && takesMargin(limit) && (
        <div className="mt-2">
          <Button aria-label={`State a margin for ${limit.id}`} onClick={() => setOpen(true)}>
            State a margin
          </Button>
        </div>
      )}
      {onMargin && !takesMargin(limit) && <p className="mt-1 text-[13px] text-muted">A margin cannot say which end it means. Change it in the code.</p>}
      {onMargin && !margin && open && (
        <MarginForm
          limit={limit}
          onCancel={() => setOpen(false)}
          onSave={(stated) => {
            setOpen(false);
            onMargin(limit.id, stated);
          }}
        />
      )}
    </li>
  );
}

/** onMargin(limit_id, { limit_id, value, unit, says } or null). Without it the table is read-only. */
export function LimitsPane({ pkg, margins = [], onMargin }) {
  if (pkg.limits.length === 0) return <Empty title="No limits found" />;
  return (
    <ul className="rounded-2xl border border-line bg-card px-4 py-1">
      {pkg.limits.map((limit) => (
        <Limit
          inputs={pkg.inputs}
          key={limit.id}
          limit={limit}
          margin={margins.find((margin) => margin.limit_id === limit.id)}
          onMargin={onMargin}
        />
      ))}
    </ul>
  );
}
