// The dial of the approval: which later changes Hive may make without asking, and how often.
import { label, margin, values, word } from "../api/words.js";

const CLASSES = "executive:envelope_class";
const ON = new Set(["on", "always on"]);

/** The classes that are on before anybody touches the dial. */
export const startAllow = () => values(CLASSES).filter((entry) => ON.has(entry.default)).map((entry) => entry.value);

const times = (count) => `${count} ${count === 1 ? "time" : "times"}`;

function budgetWords(entry, budgets) {
  if (!entry.budget || entry.budget === "none") return null;
  const left = budgets?.find((line) => line.margin === entry.budget)?.left;
  return left === undefined ? `at most ${times(margin(entry.budget).start)}` : `${times(left)} left`;
}

function Row({ title, detail, on, locked, onToggle, text }) {
  return (
    <li className="flex items-center justify-between gap-4 py-2">
      <span className="min-w-0 text-[14px]">
        {title}
        {detail && <span className="block text-[13px] text-faint">{detail}</span>}
      </span>
      <button
        aria-checked={on}
        aria-label={title}
        className={`flex min-h-9 flex-none items-center gap-2 rounded-full border px-3 text-[13px] font-medium disabled:cursor-not-allowed ${
          on ? "border-coral/60 text-ink" : "border-line-strong text-muted"
        } ${locked ? "" : "hover:border-ink"}`}
        disabled={locked}
        onClick={onToggle}
        role="switch"
        type="button"
      >
        <span aria-hidden="true" className={`flex h-4 w-7 items-center rounded-full p-0.5 ${on ? "justify-end bg-coral" : "bg-line-strong"}`}>
          <span className="size-3 rounded-full bg-panel" />
        </span>
        {text}
      </button>
    </li>
  );
}

/** value: the classes that are on. budgets: budgets_left of the mission state once the mission runs. */
export function EnvelopeDial({ value, onChange, budgets, disabled = false }) {
  const unknown = value.filter((name) => !word(CLASSES, name).known);
  const toggle = (name) => onChange(value.includes(name) ? value.filter((other) => other !== name) : [...value, name]);
  return (
    <fieldset>
      <legend className="text-[14px] font-semibold">What may Hive change without asking you?</legend>
      <ul className="mt-1 divide-y divide-line">
        {values(CLASSES).map((entry) => {
          const always = entry.default === "always on";
          const on = always || value.includes(entry.value);
          const detail = [budgetWords(entry, budgets), always && "always on"].filter(Boolean).join(", ");
          return (
            <Row
              detail={detail}
              key={entry.value}
              locked={always || disabled}
              on={on}
              onToggle={() => toggle(entry.value)}
              text={on ? "without asking" : "ask me"}
              title={entry.means}
            />
          );
        })}
        {unknown.map((name) => (
          <Row detail="This app does not know this kind of change." key={name} locked on={false} text="always ask" title={label(CLASSES, name)} />
        ))}
      </ul>
    </fieldset>
  );
}
