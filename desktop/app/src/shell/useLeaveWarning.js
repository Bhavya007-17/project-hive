// Asks before the last Hive window closes during a mission: 10 s after that the Executive suspends the mission.
import { useEffect } from "react";
import { useSlice } from "../api/store.js";

export function useLeaveWarning() {
  const mission = useSlice("mission");
  const windows = useSlice("windows");
  const needed = windows === 1 && Boolean(mission?.mission_id) && mission.state !== "ended";

  useEffect(() => {
    if (!needed) return undefined;
    function warn(event) {
      event.preventDefault();
      event.returnValue = ""; // browsers before 2024 ask only when this is set
    }
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [needed]);
}
