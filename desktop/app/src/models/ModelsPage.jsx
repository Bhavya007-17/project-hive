// The Models page: which AI model does which job, the consent for Google, and the fixed numbers. It never shows a key.
import { useEffect } from "react";
import { useMission } from "../api/hooks.js";
import { clearSlot, listSlots } from "../api/models.js";
import { useAction } from "../api/useAction.js";
import { useRequest } from "../api/useRequest.js";
import { values } from "../api/words.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Fold } from "../ui/Fold.jsx";
import { ServiceDown } from "../ui/ServiceDown.jsx";
import { CandidateTable } from "./CandidateTable.jsx";
import { JobGroup } from "./JobGroup.jsx";
import { dayOf, dayText, groupSlots, lockReason, startText } from "./modelsModel.js";

/* The Executive also tests the models when it starts, and other windows change them. Without a mission no log row says so. */
const READ_AGAIN_MS = 10_000;

function ConsentBanner({ consent, locked, onChanged }) {
  const { run, busy, error, clear } = useAction();
  const takeBack = () =>
    run(async () => {
      await clearSlot("cloud_perception");
      onChanged();
    });
  return (
    <section aria-label="Pictures to Google" className="mt-6 grid gap-3 rounded-xl border border-warn/60 bg-card px-4 py-3 text-[15px]">
      <p>
        <span className="font-semibold text-warn">Pictures from the lab go to Google.</span> Allowed by {consent.by} on {dayText(dayOf(consent.at))}.
      </p>
      <ActionError error={error} onClose={clear} />
      <div>
        <Button busy={busy} disabled={Boolean(locked)} onClick={takeBack} title={locked ?? undefined}>
          Take back the consent
        </Button>
      </div>
    </section>
  );
}

function FixedNumbers() {
  const margins = values("executive:margin");
  return (
    <section aria-label="Fixed numbers" className="mt-12">
      <Fold count={margins.length} title="Fixed numbers">
        <p className="mb-3 text-[14px] text-muted">Start values from the shared pages. Who signed them is not reported.</p>
        <table className="w-full text-left text-[14px]">
          <thead className="text-[13px] text-faint">
            <tr>
              <th className="py-2 pr-4 font-medium">What it limits</th>
              <th className="py-2 pr-4 font-medium">Start value</th>
              <th className="py-2 font-medium">Unit</th>
            </tr>
          </thead>
          <tbody>
            {margins.map(({ value: id, means, start, unit, start_label: sure }) => (
              <tr className="border-t border-line align-top" key={id}>
                <td className="py-2 pr-4">
                  {means} <span className="font-mono text-[12px] text-faint">{id}</span>
                </td>
                <td className="py-2 pr-4 tabular-nums">
                  {startText(start)}
                  {sure && <span className="block text-[13px] text-warn">{sure}</span>}
                </td>
                <td className="py-2">{unit}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Fold>
    </section>
  );
}

export default function ModelsPage() {
  const { state: mission, log, conn } = useMission();
  // The page asks again when the Executive is back and when the log says that a model was checked.
  const checks = log.filter((row) => row.event === "model_checked").length;
  const { data: slots, error, loading, reload } = useRequest(listSlots, [conn.up === true, checks]);
  const locked = lockReason(mission);
  const down = conn.up === false || error?.kind === "down";
  const answers = !down && !error;
  useEffect(() => {
    if (!answers) return undefined;
    const id = setInterval(reload, READ_AGAIN_MS);
    return () => clearInterval(id);
  }, [answers, reload]);
  const consent = slots?.find((slot) => slot.job === "cloud_perception")?.consent;

  return (
    <div className="mx-auto w-full max-w-[920px] px-4 pb-16 pt-10 sm:px-8">
      <h1 className="font-display text-[clamp(32px,3.4vw,48px)] leading-[1.05] tracking-display">Models</h1>
      <p className="mt-2 max-w-[62ch] text-[16px] leading-relaxed text-muted">
        Each job has one AI model. A test uses the same share of calls as the robots.
      </p>

      {(down || error) && (
        <div className="mt-6 grid justify-items-start gap-3">
          {down ? <ServiceDown service="exec" since={conn.up === false ? conn.since : undefined} /> : <ActionError error={error} />}
          <Button busy={loading} onClick={reload}>
            Try again
          </Button>
        </div>
      )}
      {!slots && loading && !down && <p className="mt-6 text-[15px] text-muted">Loading the models.</p>}
      {consent && <ConsentBanner consent={consent} locked={locked} onChanged={reload} />}
      {locked && (
        <p className="mt-6 rounded-xl border border-line-strong bg-card px-4 py-3 text-[15px]" role="status">
          {locked}
        </p>
      )}
      {slots?.length === 0 && <p className="mt-6 text-[15px]">No job has a model yet. Choose one for each job you need.</p>}
      {slots && (
        <div className={`mt-10 grid gap-10 ${down ? "opacity-60" : ""}`}>
          {groupSlots(slots).map((group) => (
            <JobGroup key={group.title} {...group} locked={locked} onChanged={reload} />
          ))}
        </div>
      )}
      <CandidateTable slots={slots} />
      <FixedNumbers />
    </div>
  );
}
