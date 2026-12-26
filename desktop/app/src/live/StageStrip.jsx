// The stages of the plan as one short strip: what is done, what runs, what comes.
import { TONE_DOT, TONE_TEXT } from "../ui/Chip.jsx";
import { stageStates } from "./liveModel.js";

export const STAGE_WORDS = {
  waiting: ["Not started", "faint"],
  running: ["Running", "coral"],
  failed: ["Failed", "danger"],
  interrupted: ["Interrupted", "warn"],
  done: ["Done", "live"],
};
const CURRENT = new Set(["running", "failed", "interrupted"]);

export function StageStrip({ plan, tasks }) {
  const stages = stageStates(plan, tasks);
  if (stages.length === 0) return null;
  const current = stages.find(({ state }) => CURRENT.has(state));
  return (
    <ol aria-label="Stages" className="flex flex-col gap-2 sm:flex-row">
      {stages.map((entry) => {
        const { stage, state } = entry;
        const [words, tone] = STAGE_WORDS[state];
        return (
          <li
            aria-current={entry === current ? "step" : undefined}
            className={`min-w-0 flex-1 rounded-xl border px-3 py-2 ${entry === current ? "border-coral/60 bg-card" : "border-line"}`}
            key={stage.stage}
          >
            <p className={`flex items-center gap-1.5 text-[13px] font-medium ${TONE_TEXT[tone]}`}>
              <span aria-hidden="true" className={`size-2 flex-none rounded-full ${TONE_DOT[tone]}`} />
              {words}
            </p>
            <p className="mt-0.5 text-[14px] leading-snug text-muted">
              {stage.stage}. {stage.words}
            </p>
          </li>
        );
      })}
    </ol>
  );
}
