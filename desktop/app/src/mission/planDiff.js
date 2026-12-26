// What changed between two versions of a plan. A task keeps its id for as long as it stays the same task.

/* The order of the fields in a message has no meaning, so it must not count as a change. */
const sortKeys = (_, value) =>
  value && typeof value === "object" && !Array.isArray(value)
    ? Object.fromEntries(Object.entries(value).sort(([a], [b]) => (a < b ? -1 : 1)))
    : value;
const same = (a, b) => JSON.stringify(a, sortKeys) === JSON.stringify(b, sortKeys);

function changedFields(before, after) {
  const names = new Set([...Object.keys(before), ...Object.keys(after)]);
  return [...names].filter((name) => !same(before[name], after[name]));
}

export function planDiff(previous, plan) {
  const before = new Map(previous.tasks.map((task) => [task.task_id, task]));
  const now = new Set(plan.tasks.map((task) => task.task_id));
  const added = [];
  const changed = [];
  let unchanged = 0;
  for (const task of plan.tasks) {
    const old = before.get(task.task_id);
    const fields = old ? changedFields(old, task) : [];
    if (!old) added.push(task);
    else if (fields.length) changed.push({ task_id: task.task_id, fields });
    else unchanged += 1;
  }
  return { added, removed: previous.tasks.filter((task) => !now.has(task.task_id)), changed, same: unchanged };
}
