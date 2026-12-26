// The three gateways of the play server: stop, re-arm, hold a button, hand back.

const HOLD_MS = 500; // gateway page: after 0.5 s of silence the robot is stopped
const STOPS_AFTER_MS = 400;
const HOVER_S = 120; // gateway_state page, hover_left_s: a stopped drone lands after this time
const TEXT = {
  latch_changed: "A newer stop came after the one you saw. Look at the robot again.",
  physical_stop_pressed: "The physical stop of the robot is pressed. Twist it out first.",
  physical_stop_unknown: "The robot does not report its physical stop. Say that you looked at it.",
  link_not_ok: "The link to the robot is not good yet.",
  robot_moving: "The robot is not still yet.",
  drone_in_air: "The drone flies. It is re-armed on the ground only.",
  latched: "The robot is stopped. Re-arm it first.",
  held_by_other: "Another person drives this robot by hand.",
  wrong_mode: "The robot cannot be driven by hand in the mode it is in.",
  button_locked: "This button has not passed its test yet, or is not on the robot's list.",
  id_used: "This press has ended. Press the button again.",
};
const CAUSE_WORDS = { stop_all: "STOP ALL", robot_stop: "its STOP button", app_gone: "the watch over the app", drone_down: "Drone down" };

/**
 * script.accept(method, path, body): the script's own answer, or null. mission: suspend() and note() of missionState.
 * buttons(robotId): ids of the buttons in the robot's package. calibration: { button(), hold(pressed) } of the run.
 */
export function createGateways({ fleet, script, mission, buttons, calibration, params, speed = 10, timers = globalThis }) {
  const stops = new Map(); // "robot stop_id" -> answer
  const dead = new Set(); // hold_ids that have ended
  const holds = new Map(); // robot -> { hold_id, by, timer }
  const running = new Set();

  function later(ms, act) {
    const timer = timers.setTimeout(() => {
      running.delete(timer);
      act();
    }, ms);
    running.add(timer);
    return timer;
  }

  const epoch = (robot) => fleet.get(robot).values.latch_epoch;

  function answer(robot, id, codes = []) {
    const refused = codes.map((code) => ({ code, text: TEXT[code] }));
    const accepted = codes.length === 0;
    return { status: accepted ? 200 : 409, body: { schema: "hive.gateway_answer/v1", id, accepted, refused, latch_epoch: epoch(robot) } };
  }

  function land(robot) {
    fleet.get(robot).flying = false;
    fleet.set(robot, { stop: "confirmed", hover_left_s: null });
  }

  function hover(robot, left) {
    if (!fleet.get(robot).free) return;
    if (left <= 0) return void land(robot);
    fleet.set(robot, { stop: "holding", hover_left_s: Math.round(left) });
    later(1000, () => hover(robot, left - speed));
  }

  function stop(robot, path, body) {
    const key = `${robot} ${body.stop_id}`;
    const cause = body.cause ?? "stop_all";
    const sent = () => ({ schema: "hive.stop_answer/v1", stop_id: body.stop_id, latch_epoch: epoch(robot) });
    if (stops.has(key)) return { status: 202, body: stops.get(key) };
    endHold(robot);
    if (!script.accept("POST", path, body) && !fleet.latched(robot)) {
      const by = body.by ? ` by ${body.by}` : "";
      fleet.get(robot).free = true;
      fleet.turn(robot, { stop: "stopping", stop_cause: cause });
      const flies = fleet.get(robot).flying && cause !== "drone_down";
      later(STOPS_AFTER_MS, () => (flies ? hover(robot, speed === 0 ? 0 : HOVER_S) : land(robot)));
      const words = `${cause === "stop_all" ? "STOP ALL" : `${robot} was stopped`}${by}. The mission is suspended.`;
      const about = cause === "stop_all" ? {} : { robotId: robot };
      const missionCause = cause === "drone_down" ? "robot_stop" : cause;
      mission.suspend({ cause: missionCause, words, name: body.by, ...about });
      mission.note("stop_seen", `${robot} is stopped by ${CAUSE_WORDS[cause]}.`, { cause: missionCause, robot_id: robot });
    }
    stops.set(key, sent());
    return { status: 202, body: stops.get(key) };
  }

  function rearm(robot, path, body) {
    const { free, values } = fleet.get(robot);
    if (body.latch_epoch !== epoch(robot)) return answer(robot, body.rearm_id, ["latch_changed"]);
    if (!fleet.latched(robot)) return answer(robot, body.rearm_id);
    const codes = fleet.blocked(robot);
    if (values.e_stop === "unknown" && !body.looked_at_robot) codes.push("physical_stop_unknown");
    if (codes.length) return answer(robot, body.rearm_id, codes);
    if (free || !script.accept("POST", path, body)) {
      fleet.get(robot).free = false;
      fleet.turn(robot, { stop: "none", stop_cause: null });
    }
    mission.note("rearm_seen", `${body.by} re-armed ${robot}.`, { robot_id: robot, operator_name: body.by });
    return answer(robot, body.rearm_id);
  }

  function endHold(robot) {
    const hold = holds.get(robot);
    if (!hold) return;
    timers.clearTimeout(hold.timer);
    running.delete(hold.timer);
    holds.delete(robot);
    dead.add(hold.hold_id);
    if (hold.test) calibration.hold(false);
  }

  function manual(robot, body) {
    const { hold_id, by, button, pressed } = body;
    const { mode } = fleet.get(robot).values;
    const old = holds.get(robot);
    if (!pressed) {
      if (old?.hold_id === hold_id) endHold(robot);
      dead.add(hold_id);
      return answer(robot, hold_id);
    }
    // The held step ends while the button is still down, so a press that began as a test stays one.
    const test = (old?.hold_id === hold_id && old.test) || (robot === calibration.robot && button === calibration.button());
    if (dead.has(hold_id)) return answer(robot, hold_id, ["id_used"]);
    if (fleet.latched(robot)) return answer(robot, hold_id, ["latched"]);
    if (old && old.by !== by) return answer(robot, hold_id, ["held_by_other"]);
    if (mode === "pilot") return answer(robot, hold_id, ["wrong_mode"]);
    if (!test && !buttons(robot).includes(button)) return answer(robot, hold_id, ["button_locked"]);
    if (old && old.hold_id !== hold_id) endHold(robot);
    if (test) calibration.hold(true);
    else if (mode !== "manual" || fleet.get(robot).values.mode_by !== by) {
      fleet.set(robot, { mode: "manual", mode_by: by });
      mission.suspend({ cause: "manual", robotId: robot, words: `${by} drives ${robot} by hand. The mission is suspended.`, name: by });
    }
    if (holds.has(robot)) timers.clearTimeout(holds.get(robot).timer);
    running.delete(holds.get(robot)?.timer);
    holds.set(robot, { hold_id, by, test, timer: later(HOLD_MS, () => endHold(robot)) });
    return answer(robot, hold_id);
  }

  function mode(robot, path, body) {
    if (body.mode !== "agent") return answer(robot, "agent", ["wrong_mode"]);
    endHold(robot);
    if (!script.accept("PUT", path, body) && fleet.get(robot).values.mode !== "agent") {
      mission.note("handed_back", `${body.by} handed ${robot} back.`, { robot_id: robot, operator_name: body.by });
    }
    fleet.set(robot, { mode: "agent", mode_by: body.by });
    return answer(robot, "agent");
  }

  function handle({ method, path, body }) {
    const [, robot, act] = /^\/api\/gw\/([^/]+)\/(\w+)$/.exec(path) ?? [];
    if (!robot || !fleet.get(robot)) return null;
    if (method === "GET" && act === "params" && robot === "drone-01") return { status: 200, body: params };
    if (method === "PUT" && act === "mode") return mode(robot, path, body);
    if (method !== "POST") return null;
    if (act === "stop") return stop(robot, path, body);
    if (act === "rearm") return rearm(robot, path, body);
    return act === "manual" ? manual(robot, body) : null;
  }

  return {
    handle,
    /** One sentence for each robot that a person stopped or drives by hand, outside the script. */
    notReady(ids) {
      return ids.flatMap((id) => {
        if (fleet.get(id).free) return [`Re-arm ${id} first.`];
        return fleet.get(id).values.mode === "manual" ? [`Hand ${id} back first.`] : [];
      });
    },
    close() {
      for (const timer of running) timers.clearTimeout(timer);
      running.clear();
    },
  };
}
