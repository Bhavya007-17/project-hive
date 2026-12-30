// The work list of a calibration run: all tests in the order of the plan, in three groups, with how each one ended.
import { label, means } from "../api/words.js";
import { Chip } from "../ui/Chip.jsx";
import { plainName, progress, stateChip, testSays, testState, tierGroups, triesOf } from "./calibrateModel.js";

function TestRow({ test, run, results, chosen, onChoose }) {
  const state = testState(test, run);
  const chip = stateChip(state);
  // The result of an earlier try says nothing about a test that runs again.
  const [newest] = triesOf(results, test.test_id);
  const says = state === "passed" || state === "now" ? null : (testSays(test, run) ?? (newest?.result === state ? newest.says : null));
  return (
    <li>
      <button
        aria-current={chosen || undefined}
        className={`w-full rounded-xl border px-3 py-2.5 text-left ${chosen ? "border-coral bg-raised" : "border-line bg-card hover:border-line-strong"}`}
        onClick={() => onChoose(test.test_id)}
        type="button"
      >
        <span className="flex items-center justify-between gap-3">
          <span className="text-[15px] font-medium">{plainName(test.test_id)}</span>
          <Chip title={chip.title} tone={chip.tone}>
            {chip.text}
          </Chip>
        </span>
        <span className="block text-[13px] text-muted" title={means("onboarding:test_kind", test.kind)}>
          {label("onboarding:test_kind", test.kind)}
          {test.robot_id !== run.robot_id && `, with ${test.robot_id}`}
        </span>
        {says && <span className="mt-1 block text-[13px] text-muted">{says}</span>}
        {state === "open" && test.needs.length > 0 && (
          <span className="mt-1 block text-[13px] text-faint">Needs {test.needs.map(plainName).join(", ")}</span>
        )}
      </button>
    </li>
  );
}

export function TestList({ plan, run, results, chosen, onChoose }) {
  const { done, total } = progress(plan, run);
  return (
    <nav aria-label="Tests" className="space-y-5">
      <p className="text-[14px] text-muted">
        {done} of {total} tests have a result.
      </p>
      {tierGroups(plan).map(({ tier, title, tests }) => (
        <section key={tier}>
          <h3 className="mb-2 text-[14px] font-semibold text-muted">{title}</h3>
          <ol className="space-y-2">
            {tests.map((test) => (
              <TestRow chosen={test.test_id === chosen} key={test.test_id} onChoose={onChoose} results={results} run={run} test={test} />
            ))}
          </ol>
        </section>
      ))}
    </nav>
  );
}
