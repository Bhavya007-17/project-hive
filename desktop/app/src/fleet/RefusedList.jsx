// Lists what the gateway of this robot refused in this window, newest first.
import { Card } from "../ui/Section.jsx";
import { clock } from "../ui/text.js";
import { useRefusals } from "./fleetModel.js";

export function RefusedList({ robotId }) {
  const entries = useRefusals(robotId);
  return (
    <Card title="Refused commands">
      {entries.length === 0 ? (
        <p className="text-[14px] text-muted">The gateway has refused nothing from this window.</p>
      ) : (
        <ul className="divide-y divide-line">
          {entries.flatMap(({ id, at, refused }) =>
            refused.map(({ code, text }, i) => (
              <li className="flex flex-wrap items-baseline gap-x-3 py-2 text-[14px]" key={`${id}-${i}`}>
                <time className="font-mono text-[13px] text-faint">{clock(at)}</time>
                <span className="min-w-0 flex-1 break-words">{text}</span>
                {code && <code className="font-mono text-[13px] text-faint">{code}</code>}
              </li>
            )),
          )}
        </ul>
      )}
    </Card>
  );
}
