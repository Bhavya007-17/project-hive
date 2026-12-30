// One robot of the fleet: who controls it, what it reports, what is paused, and the three things a person can do.
import { label } from "../api/words.js";
import { href } from "../shell/route.js";
import { SimTag } from "../ui/SimTag.jsx";
import { modeText } from "./fleetModel.js";
import { ModeChip } from "./ModeChip.jsx";
import { RearmButton } from "./RearmDialog.jsx";
import { RobotValues } from "./RobotValues.jsx";
import { StopRobotButton } from "./StopRobotButton.jsx";

/** The chip with its marks. An alarm also gets its meaning in words, because a title needs a mouse. */
export function RobotState({ status, waiting, stale }) {
  const { title } = modeText(status);
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center gap-2">
        <span className={stale ? "opacity-60" : ""}>
          <ModeChip status={status} />
        </span>
        {stale && <span className="text-[13px] text-warn">Old</span>}
        {status.clock?.value === "sim" && <SimTag />}
        {waiting && (
          <a className="chip text-[13px] text-warn" href={href("mission")} title={waiting}>
            Asks something
          </a>
        )}
      </div>
      {status.stop?.value === "not_held" && <p className="text-[14px] text-danger">{title}</p>}
    </div>
  );
}

/** What the Composer says about the robot: skills that are paused, and whether Hive may command it at all. */
export function RecordNotes({ record }) {
  if (!record) return <p className="text-[13px] text-faint">Paused skills: not reported</p>;
  return (
    <>
      {record.no_commands && <p className="text-[14px] text-warn">Hive may only read this robot. {record.no_commands}</p>}
      {record.paused.length > 0 && (
        <ul className="space-y-1 text-[14px]">
          {record.paused.map(({ skill, says }) => (
            <li key={skill}>
              <span className="font-medium text-warn">{label("package:skill", skill)} is paused.</span> {says}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export function RobotCard({ status, record, waiting, stale, now, name }) {
  const id = status.robot_id;
  const alarm = status.stop?.value === "not_held";
  return (
    <article aria-label={id} className={`flex flex-col gap-4 rounded-2xl border bg-card p-4 ${alarm ? "border-danger" : "border-line"}`}>
      <div className="space-y-2">
        <h2 className="text-[17px] font-semibold">
          <a className="hover:underline" href={href("fleet", id)}>
            {id}
          </a>
        </h2>
        <RobotState stale={stale} status={status} waiting={waiting} />
      </div>
      <RobotValues now={now} status={status} />
      <RecordNotes record={record} />
      <div className="mt-auto flex flex-wrap items-start gap-2 border-t border-line pt-4">
        <StopRobotButton robotId={id} />
        <a className="btn btn-secondary" href={href("fleet", id)}>
          Drive by hand
        </a>
        <RearmButton name={name} stale={stale} status={status} />
      </div>
    </article>
  );
}
