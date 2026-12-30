// The result of one try: how it ended, what it measured, where each value comes from, and the recording.
import { Chip } from "../ui/Chip.jsx";
import { Card, CopyButton } from "../ui/Section.jsx";
import { clock } from "../ui/text.js";
import { label, means } from "../api/words.js";
import { plainName, skillNames, stateChip, valueText } from "./calibrateModel.js";

/** In which run a value was measured, by whom, and when. A value that was kept names its old run. */
export function SourceText({ source }) {
  const run = source.run_id ? ` in run ${source.run_id}` : "";
  const by = source.measured_by ? ` by ${source.measured_by}` : "";
  const when = source.captured_at ? ` at ${clock(source.captured_at)}` : "";
  return <span title={means("package:source_kind", source.kind)}>{`${label("package:source_kind", source.kind)}${run}${by}${when}`}</span>;
}

export function Measured({ value, before }) {
  const { about, unit, source, rests_on } = value;
  return (
    <li className="border-t border-line py-2 first:border-t-0">
      <p className="flex flex-wrap justify-between gap-x-4 text-[15px]">
        <span title={about}>{plainName(about)}</span>
        <span className="font-medium">{valueText(value.value, unit)}</span>
      </p>
      {before !== undefined && <p className="text-[14px] text-muted">{before === null ? "It had no value before." : `Before: ${before}`}</p>}
      <p className="text-[13px] text-muted">
        <SourceText source={source} />. Fit error {valueText(source.fit_error, unit === "m, rad" ? undefined : unit)}.
        {rests_on.length > 0 && ` Rests on ${rests_on.join(", ")}.`}
      </p>
    </li>
  );
}

export function ResultCard({ result, skills = [] }) {
  const chip = stateChip(result.result);
  const failed = result.result === "failed";
  return (
    <Card
      actions={
        <Chip title={chip.title} tone={chip.tone}>
          {chip.text}
        </Chip>
      }
      title={`${plainName(result.test_id)}, try ${result.try}`}
      tone={failed ? "danger" : undefined}
    >
      <div className="space-y-2 text-[14px]">
        {result.says && (
          <p className="text-[15px]">
            {result.says}
            {result.step ? ` This was step ${result.step}.` : ""}
          </p>
        )}
        {failed && skills.length > 0 && <p>The robot loses: {skillNames(skills)}.</p>}
        {result.measured.length > 0 ? (
          <ul aria-label="Measured values">
            {result.measured.map((value) => (
              <Measured key={value.about} value={value} />
            ))}
          </ul>
        ) : (
          <p className="text-muted">This try measured no value.</p>
        )}
        <p className="text-muted">
          Ended at {clock(result.ended_at)}.{result.watcher && ` ${result.watcher} stood at the physical stop.`}
          {result.pilot && ` ${result.pilot} held the radio.`}
        </p>
        {result.recording && (
          <p className="flex flex-wrap items-center gap-2">
            <span className="text-muted">Recording</span>
            <code className="break-all font-mono text-[13px]">{result.recording}</code>
            <CopyButton label="Copy path" text={result.recording} />
          </p>
        )}
      </div>
    </Card>
  );
}
