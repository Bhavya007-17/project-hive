// Stops one robot, straight at its gateway. The result shows in the same list as STOP ALL.
import { stopRobot } from "../stop/useStop.js";
import { Button } from "../ui/Button.jsx";

export function StopRobotButton({ robotId }) {
  return (
    <Button kind="danger" onClick={() => stopRobot(robotId)} title={`Stop ${robotId}`}>
      Stop this robot
    </Button>
  );
}
