// The hand-drive buttons of a robot, and how Hive reaches, commands and stops it.
import { label, means } from "../api/words.js";
import { Chip } from "../ui/Chip.jsx";
import { Card, Empty } from "../ui/Section.jsx";
import { quantityText } from "./reviewModel.js";

const RELEASE = { zero_speed: "Speed goes to zero", hold_place: "Holds its place", nothing: "Nothing" };

const sent = (values) => values.map(({ field, value, unit }) => `${field} ${quantityText(value, unit)}`).join(", ") || "no number";

function Control({ control }) {
  const { label: text, button, values, limits, on_release, needs_step, passed } = control;
  return (
    <li className="border-t border-line py-3 first:border-t-0">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <h4 className="font-semibold">{text}</h4>
        <Chip tone={passed ? "live" : "faint"}>{passed ? "Tested" : "Not tested"}</Chip>
      </div>
      <p className="mt-1 text-[14px] text-muted">
        {means("package:control_button", button)} Sends {sent(values)}.
      </p>
      <p className="text-[14px] text-muted">
        {!passed && `Off until this test passes: ${label("gateway:calibration_step_kind", needs_step)}. `}
        On release: {RELEASE[on_release] ?? "not reported"}. Limits: {limits.join(", ") || "none"}.
      </p>
    </li>
  );
}

function Join({ join }) {
  return (
    <Card title="How Hive commands it">
      <p className="text-[14px]">{join.may_command ? "Hive may command this robot." : "Hive only reads this robot. It sends no commands."}</p>
      <ul className="mt-2 space-y-1 text-[14px] text-muted">
        {join.command_inputs.map((input) => (
          <li className="break-words" key={input.id}>
            {input.id}: <span className="font-mono text-[13px]">{input.target}</span>.{" "}
            {input.timeout_s === undefined ? "Its timeout is not reported." : `Without a new command for ${quantityText(input.timeout_s, "s")}:`}{" "}
            {input.on_timeout ?? "What it does then is not reported."}
          </li>
        ))}
        {join.other_command_sources.map((other) => (
          <li className={other.declared ? "" : "text-warn"} key={other.what}>
            {other.what} can command it too{other.declared ? "." : ", and nobody declared it."}
          </li>
        ))}
        {join.settings_to_change?.map((text) => (
          <li className="text-warn" key={text}>
            The owner must change a setting: {text}
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function RemotePane({ pkg }) {
  const { stop, controls } = pkg.remote_control;
  return (
    <div className="space-y-4">
      <Card title="What STOP does">
        <p className="text-[14px]">{stop}</p>
      </Card>
      {controls.length === 0 ? (
        <Empty title="No buttons">No command of this robot was matched, so nobody can drive it by hand.</Empty>
      ) : (
        <ul className="rounded-2xl border border-line bg-card px-4 py-1">
          {controls.map((control) => (
            <Control control={control} key={control.id} />
          ))}
        </ul>
      )}
      <Join join={pkg.join} />
    </div>
  );
}
