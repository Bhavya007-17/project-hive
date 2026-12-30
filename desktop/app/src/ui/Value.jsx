// One value of hive.fleet_status/v1 with its source: who said it and how old it is.
import { ago } from "./text.js";
import { label, means } from "../api/words.js";
import { TONE_TEXT } from "./Chip.jsx";
import { Eyebrow } from "./Section.jsx";

export function Value({ name, field, now, format = String, list, tone, staleAfterS = 3 }) {
  let text;
  let title;
  let shownTone = tone;
  let note = "";
  if (field === undefined || field === null) {
    text = "not reported";
    shownTone = "faint";
  } else if (field.value === "unknown") {
    text = "Unknown";
    shownTone = "warn";
  } else if (list) {
    text = label(list, field.value);
    title = means(list, field.value);
  } else {
    text = format(field.value);
  }

  const old = Number.isFinite(field?.seen_at) && Number.isFinite(now) && now - field.seen_at > staleAfterS;
  if (field) {
    const age = Number.isFinite(field.seen_at) && Number.isFinite(now) ? ago(field.seen_at, now) : "";
    note = [field.from, age].filter(Boolean).join(", ");
  }

  return (
    <div className={old ? "opacity-60" : ""}>
      <Eyebrow>{name}</Eyebrow>
      <p className={`text-[15px] font-medium ${TONE_TEXT[shownTone] ?? "text-ink"}`} title={title}>
        {text}
        {old && <span className="ml-2 font-mono text-[12px] text-warn">old</span>}
      </p>
      {note && <p className="font-mono text-[12px] text-faint">{note}</p>}
    </div>
  );
}
