// The step that moves only while a person holds the button. The hold goes straight to the gateway of the robot.
import { HoldButton } from "../manual/HoldButton.jsx";
import { ActionError } from "../ui/ActionError.jsx";
import { Card } from "../ui/Section.jsx";
import { capWords, stepWords } from "./calibrateModel.js";

export function HoldStep({ run, step, hold, robotId = run.robot_id, blocked = null }) {
  const button = run.now?.hold_button;
  if (!button) return null;
  const active = hold.held?.robotId === robotId && hold.held.button === button;
  const words = stepWords(step);
  const caps = capWords(step);

  return (
    <Card title={words} tone="coral">
      {step.says !== words && <p className="text-[15px]">{step.says}</p>}
      {caps && <p className="mt-1 text-[14px] text-muted">{caps}</p>}
      <div className="mt-4 space-y-2 max-sm:hidden">
        {/* The key ends a hold when the next step begins: that one needs a press of its own. */}
        <HoldButton
          active={active}
          className="min-h-20 w-full max-w-md text-[17px]"
          enabled={blocked === null}
          key={button}
          label="Hold to move"
          onPress={() => hold.press(robotId, button)}
          onRelease={hold.release}
          reason={blocked}
        />
        <p className={`text-[14px] ${blocked ? "text-warn" : "text-muted"}`} role="status">
          {blocked ?? "The robot moves only while you hold the button."}
        </p>
      </div>
      <p className="mt-4 text-[14px] text-muted sm:hidden">Moving the robot works only at the desktop screen.</p>
      {hold.error && hold.robotId === robotId && (
        <div className="mt-3">
          <ActionError error={hold.error} />
        </div>
      )}
    </Card>
  );
}
