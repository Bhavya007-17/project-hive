// Puts new messages of a mission together with what is already known. Pure functions, no I/O.

const LOG_LIMIT = 500;

/** The newest state wins. Most answers leave out the plan and the arena report; those two are kept. */
export function mergeMission(old, next) {
  if (!next) return old ?? null;
  if (!old || old.mission_id !== next.mission_id) return next;
  if (next.last_event < old.last_event) return old;

  const merged = { ...next };
  if (!next.plan && old.plan) merged.plan = old.plan;
  if (!next.arena && old.arena) merged.arena = old.arena;
  const samePlan = merged.plan?.plan_version === old.plan?.plan_version;
  if (!next.tasks && old.tasks && samePlan) merged.tasks = old.tasks;
  return merged;
}

/** One entry for each plan version, in the order of the versions. The later message of a version wins. */
export function addPlan(plans, plan) {
  if (!plan) return plans;
  const others = plans.filter((p) => p.plan_version !== plan.plan_version);
  return [...others, plan].sort((a, b) => a.plan_version - b.plan_version);
}

export function addEvent({ log, plans }, event) {
  const message = event.message;
  return {
    log: [...log, event].slice(-LOG_LIMIT),
    plans: message?.schema === "hive.plan/v1" ? addPlan(plans, message) : plans,
  };
}
