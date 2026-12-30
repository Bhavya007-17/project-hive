// What the header says about the services, the mission and the right to move, as plain functions of the slices.
import { SERVICES } from "../api/request.js";
import { label } from "../api/words.js";
import { duration } from "../ui/text.js";

const WATCHED = ["exec", "fleet"];

export function liveStatus(conn, sim) {
  const down = WATCHED.filter((service) => conn[service].up !== true).map((service) => {
    const { name, still } = SERVICES[service];
    // null means that the first try is still running, which is not a failure.
    const words = conn[service].up === null ? `${name}: connecting.` : `${name} does not answer. ${still}`;
    return { service, words };
  });
  const well = `The Executive and the fleet service answer.${sim ? " At least one robot is simulated." : ""}`;
  return { ok: down.length === 0, text: down.length ? down.map((line) => line.words).join(" ") : well, down };
}

export function missionPill(mission, startedAt, now) {
  if (!mission?.mission_id) return null;
  const parts = [mission.mission_id, label("executive:mission_state", mission.state)];
  if (Number.isFinite(startedAt) && Number.isFinite(now)) parts.push(duration(Math.max(0, now - startedAt)));
  return parts.join(", ");
}

/* The clock of the pill: from the first event of the mission to now, or to its end. No event, no time. */
export function missionClock(mission, log, now) {
  const at = (event) => log.find((row) => row.mission_id === mission?.mission_id && row.event === event)?.at;
  return { startedAt: at("mission_created"), now: mission?.state === "ended" ? at("ended") : now };
}

export const movingRobot = (mission) => mission?.grants?.find((grant) => grant.resource === "motion")?.robot_id ?? null;
