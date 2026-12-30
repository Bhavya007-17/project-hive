// What changed on a robot since its approval, and the way back: add it again.
import { label, means } from "../api/words.js";
import { go } from "../shell/route.js";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";
import { dateTime, shortHash } from "./reviewModel.js";

const isHash = (text) => /^sha256:[0-9a-f]{64}$/.test(text);

function Side({ name, text }) {
  return (
    <p className="min-w-0 break-words">
      <span className="text-faint">{name}</span>{" "}
      <span className="font-mono text-[13px]" title={text}>
        {isHash(text) ? shortHash(text) : text}
      </span>
    </p>
  );
}

export function DriftCard({ drift }) {
  if (!drift) return null;
  const { robot_id, version, found_at, changes, stale_facts, paused } = drift;
  return (
    <Card
      actions={
        <Button aria-label={`Add ${robot_id} again`} onClick={() => go("composer", "add", robot_id)}>
          Add again
        </Button>
      }
      title="It changed since the approval"
      tone="warn"
    >
      <p className="text-[14px] text-muted">
        Compared with version {version}, found {dateTime(found_at)}.
      </p>
      <ul className="mt-2 space-y-2 text-[14px]">
        {changes.map((change, i) => (
          <li key={i}>
            <p className="break-words font-semibold">{change.what}</p>
            <p className="text-muted">
              {means("onboarding:drift_kind", change.kind)}
              {change.difference && ` ${means("onboarding:graph_difference", change.difference)}`}
            </p>
            <div className="flex flex-wrap gap-x-6">
              <Side name="Approved" text={change.approved} />
              <Side name="Now" text={change.now} />
            </div>
          </li>
        ))}
      </ul>
      {paused.length > 0 && (
        <p className="mt-3 text-[14px]">
          Paused until it is added again: {paused.map(({ skill }) => label("package:skill", skill)).join(", ")}.
        </p>
      )}
      {stale_facts.length > 0 && (
        <p className="mt-1 break-words text-[14px] text-muted">No longer sure: {stale_facts.join(", ")}.</p>
      )}
    </Card>
  );
}
