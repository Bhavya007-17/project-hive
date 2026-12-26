// Says where one value comes from: the line of code, the body file, the test, or the person who stated it.
import { label, means } from "../api/words.js";
import { Fold } from "../ui/Fold.jsx";
import { number } from "../ui/text.js";
import { dateTime } from "./reviewModel.js";

const baseName = (path) => path.split("/").at(-1);

function placeInFile({ file, lines, ref }, input) {
  const name = baseName(file ?? input?.path ?? "");
  const [from, to] = lines ?? [];
  const range = lines ? `:${from}${to === from ? "" : `-${to}`}` : "";
  return [name && `${name}${range}`, ref].filter(Boolean).join(", ");
}

/** The place in a few words, and the longer facts that belong to it. */
function describe(source, input) {
  if (source.kind === "safety_margin") {
    return {
      place: `Stated by ${source.stated_by ?? "nobody named"}`,
      more: [source.stated_at !== undefined && dateTime(source.stated_at), source.reason],
    };
  }
  if (source.kind === "observed_live" || source.kind === "measured") {
    const by = source.measured_by ? ` by ${source.measured_by}` : "";
    return {
      place: `${label("package:source_kind", source.kind)}${by} in run ${source.run_id ?? "not reported"}`,
      more: [
        source.captured_at !== undefined && dateTime(source.captured_at),
        source.fit_error !== undefined && `off by up to ${number(source.fit_error, "", 4)}`,
      ],
    };
  }
  return {
    place: placeInFile(source, input) || label("package:source_kind", source.kind),
    more: [
      source.file && baseName(source.file) !== source.file && source.file,
      input && input.path !== source.file && `from ${input.path}`,
      input?.commit && `commit ${input.commit.slice(0, 12)}`,
    ],
  };
}

export function SourceLink({ source, inputs = [] }) {
  const input = inputs.find((entry) => entry.id === source.input);
  const { place, more } = describe(source, input);
  return (
    <div className="text-[13px] text-muted">
      <p className="break-words">
        <span className={input || source.file ? "font-mono text-ink" : "text-ink"} title={means("package:source_kind", source.kind)}>
          {place}
        </span>
        {more.filter(Boolean).map((text) => (
          <span key={text}>, {text}</span>
        ))}
      </p>
      {source.quote && (
        <Fold title="Show the lines">
          <p className="text-faint">text from the robot&apos;s code</p>
          <pre className="mt-1 max-w-full overflow-x-auto whitespace-pre-wrap break-words rounded-lg bg-panel p-3 font-mono text-[13px] text-ink">
            {source.quote}
          </pre>
        </Fold>
      )}
    </div>
  );
}
