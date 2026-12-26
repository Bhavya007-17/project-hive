// What is different from the plan before: added, changed and missing tasks, and why there is another plan.
import { label } from "../api/words.js";
import { taskName, taskNames } from "../ui/text.js";
import { planDiff } from "./planDiff.js";
import { checkWords, needsWords } from "./planText.js";

const FIELD = {
  stage: "Stage",
  kind: "Kind",
  words: "Task",
  robot_id: "Robot",
  why_robot: "Why this robot",
  person: "Person step",
  after: "After",
  only_if_unproven: "Only if not proved",
  handoff_id: "Handoff",
  needs: "Rights",
  pre: "Before it starts",
  hold: "While it runs",
  success: "Done when",
};

function valueText(field, task, goalChecks) {
  const value = task[field];
  if (value === undefined || value.length === 0) return "nothing";
  if (field === "after") return taskNames(value);
  if (field === "only_if_unproven") return taskName(value);
  if (field === "needs") return needsWords(task);
  if (field === "kind") return label("executive:task_kind", value);
  if (field === "person") return [label("executive:person_step", value.step), ...(value.about ?? [])].join(", ");
  if (["pre", "hold", "success"].includes(field)) return value.map((check) => checkWords(check, goalChecks)).join("; ");
  return String(value);
}

function Group({ title, children }) {
  return (
    <div>
      <p className="text-[14px] font-semibold">{title}</p>
      <ul aria-label={title} className="mt-1 space-y-1 text-[14px] text-muted">
        {children}
      </ul>
    </div>
  );
}

function Change({ task_id, field, before, after }) {
  return (
    <li>
      {taskName(task_id)}, {FIELD[field] ?? field}:{" "}
      {before === after ? (
        `${after}. The words are the same, but a detail behind them changed.`
      ) : (
        <>
          <del className="text-faint">{before}</del> <ins className="no-underline text-ink">{after}</ins>
        </>
      )}
    </li>
  );
}

/** reason: the words that led to this version, when the log has them. */
export function PlanChanges({ previous, plan, reason }) {
  const { added, removed, changed, same } = planDiff(previous, plan);
  const byId = (source, id) => source.tasks.find((task) => task.task_id === id);
  return (
    <section aria-label={`Changes from plan ${previous.plan_version}`} className="space-y-3 rounded-xl bg-raised px-4 py-3">
      <div>
        <h4 className="text-[14px] font-semibold">What changed from plan {previous.plan_version}</h4>
        {reason && <p className="text-[14px] text-muted">Why: {reason}</p>}
        {plan.change && <p className="text-[14px] text-muted">{plan.change.words}</p>}
      </div>
      {added.length > 0 && (
        <Group title="Added">
          {added.map((task) => (
            <li key={task.task_id}>
              {taskName(task.task_id)}, {task.robot_id ?? "person"}: {task.words}
            </li>
          ))}
        </Group>
      )}
      {changed.length > 0 && (
        <Group title="Changed">
          {changed.map(({ task_id, fields }) =>
            fields.map((field) => (
              <Change
                after={valueText(field, byId(plan, task_id), plan.goal_checks)}
                before={valueText(field, byId(previous, task_id), previous.goal_checks)}
                field={field}
                key={`${task_id}-${field}`}
                task_id={task_id}
              />
            )),
          )}
        </Group>
      )}
      {removed.length > 0 && (
        <Group title="Not in this plan">
          <li>
            <del className="text-faint">{taskNames(removed.map((task) => task.task_id))}</del>. Finished tasks are left out too.
          </li>
        </Group>
      )}
      <p className="text-[14px] text-faint">{same === 1 ? "1 task stays the same." : `${same} tasks stay the same.`}</p>
    </section>
  );
}
