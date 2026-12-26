// The values one robot reports, each with its source and age. A value nobody sent is shown as not reported.
import { margin, word } from "../api/words.js";
import { duration, number } from "../ui/text.js";
import { Value } from "../ui/Value.jsx";

const LINK_TONE = { ok: "live", amber: "warn", lost: "danger", back: "warn" };
const CLOCK_TONE = { synced: "live", sim: undefined, degraded: "warn" };
const E_STOP_TONE = { on: "danger", off: undefined };
const ONBOARDING_TONE = { live: "live" };
const SLOW = margin("M-slow").start;
const QUIET = margin("M-quiet").start;

/* A word the app does not know needs a look. It must not look like a good value. */
const toneOf = (list, field, tones) => (field && !word(list, field.value).known ? "warn" : tones[field?.value]);

function thinkingTone({ value }) {
  if (value > QUIET) return "danger";
  return value > SLOW ? "warn" : undefined;
}

function cleanRuns(count, level) {
  const known = level && level.value !== "unknown";
  return `${count} clean ${count === 1 ? "run" : "runs"} ${known ? `at ${level.value}` : "at a speed level that is not reported"}`;
}

export function RobotValues({ status, now, all = false }) {
  const listed = (name, field, list, tones, rest) => (
    <Value field={field} list={list} name={name} now={now} tone={toneOf(list, field, tones)} {...rest} />
  );
  const { link, link_age_s, clock, e_stop, battery_v, thinking_s, hover_left_s, failsafes_fit, onboarding, clean_runs, speed_level } = status;
  // The page has no field for the kind of robot. The first part of the id is the only sign.
  const drone = status.robot_id.startsWith("drone-");

  return (
    <div className="grid grid-cols-2 gap-x-4 gap-y-3">
      {listed("Link", link, "gateway:link_state", LINK_TONE)}
      <Value
        field={link_age_s}
        format={(s) => number(s, "s")}
        name="Last message"
        now={now}
        tone={toneOf("gateway:link_state", link, LINK_TONE)}
      />
      {listed("Clock", clock, "gateway:clock_state", CLOCK_TONE)}
      <div>
        {listed("Physical stop", e_stop, "gateway:e_stop_state", E_STOP_TONE)}
        {e_stop?.value === "unknown" && <p className="text-[13px] text-muted">The robot does not say.</p>}
      </div>
      <Value field={battery_v} format={(v) => number(v, "V", 1)} name="Battery" now={now} />
      {listed("Onboarding", onboarding, "onboarding:robot_state", ONBOARDING_TONE, { staleAfterS: Infinity })}
      <Value field={clean_runs} format={(n) => cleanRuns(n, speed_level)} name="Clean runs" now={now} staleAfterS={Infinity} />
      {/* The page leaves this field out when the model is not thinking. */}
      {thinking_s && <Value field={thinking_s} format={duration} name="Model is thinking" now={now} tone={thinkingTone(thinking_s)} />}
      {hover_left_s && <Value field={hover_left_s} format={duration} name="Lands in" now={now} tone="warn" />}
      {drone && (
        <Value
          field={failsafes_fit}
          format={(fit) => (fit ? "Fit" : "Safety settings do not fit. The drone does not fly.")}
          name="Safety settings"
          now={now}
          tone={failsafes_fit?.value === false ? "danger" : "live"}
        />
      )}
      {all && status.stop?.value !== "none" && listed("Cause of the stop", status.stop_cause, "gateway:latch_cause", {})}
      {all && <Value field={status.latch_epoch} name="Number of the stop" now={now} />}
    </div>
  );
}
