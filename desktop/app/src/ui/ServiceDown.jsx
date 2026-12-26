// Says which service does not answer and what still works. Data that was on screen stays; this only explains it.
import { SERVICES } from "../api/request.js";
import { clock } from "./text.js";

export function ServiceDown({ service, since, compact = false }) {
  const info = SERVICES[service];
  if (!info) throw new Error(`Unknown service "${service}".`);
  const heard = since ? ` No answer since ${clock(since)}.` : "";
  if (compact) {
    return (
      <p className="text-[13px] text-warn" role="status">
        {info.name} does not answer.
      </p>
    );
  }
  return (
    <div className="rounded-xl border border-warn/60 bg-card px-4 py-3 text-[14px]" role="status">
      <p className="font-semibold text-warn">{info.name} does not answer.</p>
      <p className="mt-0.5 text-muted">
        {info.still}
        {heard}
      </p>
    </div>
  );
}
