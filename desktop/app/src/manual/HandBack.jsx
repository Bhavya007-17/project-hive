// Hands a robot back to its agent after manual driving or a pilot take-over, with the name of the person on it.
import { handBack } from "../api/gateway.js";
import { useName } from "../api/session.js";
import { useAction } from "../api/useAction.js";
import { word } from "../api/words.js";
import { noteRefusal } from "../fleet/fleetModel.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";

function whyNot(status, name) {
  const mode = status?.mode?.value;
  const by = status?.mode_by?.value;
  if (mode === undefined) return "The robot's mode is not reported.";
  if (mode === "pilot") return null;
  if (mode === "agent") return "The agent may drive this robot already.";
  if (mode === "test") return "A calibration run has control";
  if (mode !== "manual") return word("gateway:control_mode", mode).means;
  if (!by) return "The name of the driver is not reported.";
  return by === name ? null : `Only ${by} can hand it back.`;
}

export function HandBack({ robotId, status }) {
  const name = useName();
  const { run, busy, error, clear } = useAction();
  const reason = whyNot(status, name);

  const press = () =>
    run(async () => {
      try {
        return await handBack(robotId);
      } catch (refused) {
        if (refused.kind === "refused") noteRefusal(robotId, refused);
        throw refused;
      }
    });

  return (
    <div className="space-y-2">
      {status?.mode?.value === "pilot" && (
        <p className="text-[14px] text-warn">Press this only after the pilot has let go.</p>
      )}
      <Button busy={busy} disabled={reason !== null} onClick={press} reason={reason}>
        Hand back to the agent
      </Button>
      <ActionError error={error} onClose={clear} />
    </div>
  );
}
