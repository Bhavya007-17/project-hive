// The list under the STOP ALL button: one line per robot, open until the person closes it.
import { TONE_TEXT } from "../ui/Chip.jsx";
import { CloseIcon } from "../ui/icons.jsx";
import { clock } from "../ui/text.js";

const LIST =
  "absolute inset-x-0 top-full z-40 rounded-b-xl border border-danger/50 bg-raised p-4 shadow-float " +
  "sm:left-auto sm:right-4 sm:mt-2 sm:w-[420px] sm:rounded-xl";

export function StopResults({ run, onClose }) {
  return (
    <div aria-label="STOP ALL results" className={LIST} role="status">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[15px] font-semibold">{run.title}</p>
          <p className="text-[13px] text-faint">Software stop, not an emergency stop. Pressed at {clock(run.at)}.</p>
        </div>
        <button aria-label="Close STOP ALL results" className="ctl size-8 hover:bg-hover" onClick={onClose} type="button">
          <CloseIcon size={16} />
        </button>
      </div>
      <ul className="mt-3 grid gap-1.5 text-[14px]">
        {run.lines.map((line) => (
          <li className="flex items-baseline justify-between gap-3" data-testid={`stop-line-${line.robotId}`} key={line.robotId}>
            <span className="flex-none font-medium">{line.robotId}</span>
            <span className={`text-right font-mono text-[13px] ${TONE_TEXT[line.tone]}`}>{line.text}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
