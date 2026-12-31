// Every candidate of the model tests with its score, cost and license. Read from desktop/models/candidates.json.
import { label } from "../api/words.js";
import { SectionHead } from "../ui/Section.jsx";
import { candidatesFor, GROUPS } from "./modelsModel.js";

const COLUMNS = ["Job", "Model", "Score", "Cost", "License", "In use"];

/** Whether a job, or one robot in it, uses this model now. */
function inUse(row, slots) {
  if (!slots) return "not reported";
  const used = slots.some((slot) => slot.job === row.job && slot.model_id === row.model && (!row.address || slot.endpoint === row.address));
  return used ? "in use" : "no";
}

export function CandidateTable({ slots }) {
  const rows = GROUPS.flatMap(([, jobs]) => jobs).flatMap(candidatesFor);
  return (
    <section aria-label="Candidates" className="mt-12">
      <SectionHead title="Candidates" />
      <p className="mb-3 text-[14px] text-muted">A score is from 0 to 1, from the small first test of the job.</p>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-[14px]">
          <thead className="text-[13px] text-faint">
            <tr>
              {COLUMNS.map((name) => (
                <th className="py-2 pr-4 font-medium" key={name}>
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr className="border-t border-line align-top" key={`${row.job} ${row.model}`}>
                <td className="py-2 pr-4">{label("executive:model_job", row.job)}</td>
                <td className="break-all py-2 pr-4 font-mono text-[13px]">{row.model}</td>
                <td className="py-2 pr-4 tabular-nums">
                  {row.score === null ? "not measured" : row.score.toFixed(2)}
                  {row.score !== null && row.date && <span className="block text-[13px] text-faint">{row.date}</span>}
                  {row.score !== null && row.test && <span className="block text-[13px] text-warn">{row.test}</span>}
                </td>
                <td className="py-2 pr-4">{row.cost ?? "not reported"}</td>
                <td className="py-2 pr-4">{row.license}</td>
                <td className="py-2">{inUse(row, slots)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
