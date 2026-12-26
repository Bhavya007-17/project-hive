// One step of a test: its number, what happens, and how far it got.
import { TONE_TEXT } from "../ui/Chip.jsx";
import { stepWords } from "./calibrateModel.js";

const STATES = {
  done: { text: "Done", tone: "live" },
  now: { text: "Now", tone: "coral" },
  decided: { text: "Ended here", tone: "warn" },
  open: { text: "Not run", tone: "faint" },
};

export function StepLine({ step, state }) {
  const { text, tone } = STATES[state];
  return (
    <li aria-current={state === "now" ? "step" : undefined} className="flex items-baseline justify-between gap-4 text-[15px]">
      <span className={state === "open" ? "text-muted" : ""}>{stepWords(step)}</span>
      <span className={`flex-none text-[13px] ${TONE_TEXT[tone]}`}>{text}</span>
    </li>
  );
}
