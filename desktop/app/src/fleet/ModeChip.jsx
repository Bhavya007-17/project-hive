// Says in one chip who controls the robot, or that it is stopped and why.
import { Chip } from "../ui/Chip.jsx";
import { modeText } from "./fleetModel.js";

export function ModeChip({ status }) {
  const { text, tone, title } = modeText(status);
  return (
    <Chip dot title={title} tone={tone}>
      {text}
    </Chip>
  );
}
