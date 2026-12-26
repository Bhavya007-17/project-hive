// The fleet service of the play server: one record for each robot, kept up to date from the played gateway lines.
const ROBOT = /^(?:POST|PUT) \/api\/gw\/([^/]+)\/(\w+)$/;
const GATEWAY_FIELDS = ["link", "link_age_s", "clock", "stop", "stop_cause", "latch_epoch", "e_stop", "mode", "mode_by", "battery_v", "hover_left_s"];

/** sample: a hive.fleet_status/v1 to start from. onChange(): something a screen shows has changed. */
export function createFleetState({ sample, now, onChange = () => {} }) {
  let robots = new Map();

  function load(status) {
    robots = new Map(status.robots.map((entry) => [entry.robot_id, begin(entry, robots.get(entry.robot_id))]));
  }

  // shift: stops and re-arms outside the script raise the latch number, so it runs ahead of the one in the file.
  function begin(entry, before) {
    const { robot_id, onboarding, rearm_blocked, ...fields } = structuredClone(entry);
    const values = Object.fromEntries(Object.entries(fields).map(([key, field]) => [key, field.value]));
    const epoch = values.latch_epoch;
    return { robot_id, onboarding, values, epoch, shift: before?.shift ?? 0, free: false, flying: false, quietSince: null };
  }

  const get = (id) => robots.get(id);

  function blocked({ values, flying }) {
    const reasons = [];
    if (["amber", "lost"].includes(values.link)) reasons.push("link_not_ok");
    if (values.e_stop === "on") reasons.push("physical_stop_pressed");
    if (flying) reasons.push("drone_in_air");
    else if (values.stop === "stopping") reasons.push("robot_moving");
    return reasons;
  }

  function set(id, values) {
    const robot = get(id);
    for (const [key, value] of Object.entries(values)) {
      if (value === null || value === undefined) delete robot.values[key];
      else robot.values[key] = value;
    }
    onChange();
  }

  // Script lines that are older than a re-arm done ahead of its turn must not close the latch again.
  function latch(robot, epoch, values) {
    if (epoch < robot.epoch) return;
    robot.epoch = epoch;
    if (!robot.free) set(robot.robot_id, { ...values, latch_epoch: epoch + robot.shift });
  }

  function applyGateway(body) {
    const robot = get(body.robot_id);
    if (!robot) return;
    robot.flying = body.drone?.landed_state === "in_air";
    const { link, mode, mode_by = null, battery_v = null, drone } = body;
    latch(robot, body.latch_epoch, { stop: body.stop_state, stop_cause: body.latched ? body.cause : null, e_stop: body.e_stop });
    set(robot.robot_id, { link: link.state, link_age_s: link.age_s ?? null, mode, mode_by, battery_v, hover_left_s: drone?.hover_left_s ?? null });
  }

  function apply(line, { stopCause = "stop_all" } = {}) {
    const { schema, body } = line;
    if (schema === "hive.fleet_status/v1") load(body);
    if (schema === "hive.gateway_state/v1") applyGateway(body);
    if (schema === "hive.heartbeat/v1" && get(body.robot_id)) {
      const robot = get(body.robot_id);
      robot.quietSince = body.model_state === "ok" ? null : (robot.quietSince ?? body.at);
      onChange();
    }
    const [, id, act] = ROBOT.exec(line.carrier ?? "") ?? [];
    if (schema === "hive.stop_answer/v1") latch(get(id), body.latch_epoch, { stop: "stopping", stop_cause: stopCause });
    if (schema !== "hive.gateway_answer/v1" || !body.accepted || !get(id)) return;
    if (act === "rearm") latch(get(id), body.latch_epoch, { stop: "none", stop_cause: null });
    if (act === "mode") set(id, { mode: "agent" });
  }

  function entry(robot) {
    const at = now();
    const { values } = robot;
    const field = (value, from, seen_at = at) => ({ value, from, seen_at });
    const out = { robot_id: robot.robot_id, onboarding: robot.onboarding };
    for (const key of GATEWAY_FIELDS) if (values[key] !== undefined) out[key] = field(values[key], "gateway");
    // Every robot runs on the clock of this server. The app puts the SIM tag on each screen because of this word.
    out.clock = field("sim", "gateway");
    if (robot.quietSince !== null) out.thinking_s = field(Math.max(0, Math.round((at - robot.quietSince) * 10) / 10), "agent");
    return { ...out, rearm_blocked: blocked(robot) };
  }

  const status = () => ({ schema: "hive.fleet_status/v1", sent_at: now(), robots: [...robots.values()].map(entry) });

  load(sample);
  return {
    apply,
    get,
    set,
    status,
    blocked: (id) => blocked(get(id)),
    latched: (id) => get(id).values.stop !== "none",
    /** Closes or opens the latch outside the script. */
    turn(id, values) {
      const robot = get(id);
      robot.shift += 1;
      set(id, { ...values, latch_epoch: robot.values.latch_epoch + 1 });
    },
    handle: ({ method, path }) => (method === "GET" && path === "/api/fleet" ? { status: 200, body: status() } : null),
  };
}
