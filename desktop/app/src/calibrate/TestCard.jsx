// One test of the calibration: its steps, what a person must do now, a stop button for the robot, and the results.
import { sendTestCommand } from "../api/composer.js";
import { requireName } from "../api/session.js";
import { useNow } from "../api/time.js";
import { useAction } from "../api/useAction.js";
import { label, means } from "../api/words.js";
import { StopRobotButton } from "../fleet/StopRobotButton.jsx";
import { useHold } from "../manual/useHold.js";
import { Chip } from "../ui/Chip.jsx";
import { Fold } from "../ui/Fold.jsx";
import { PersonStep } from "../ui/PersonStep.jsx";
import { Card } from "../ui/Section.jsx";
import { Value } from "../ui/Value.jsx";
import {
  holdProblem,
  plainName,
  skillNames,
  startProblem,
  stateChip,
  stepState,
  stepWords,
  testSays,
  testState,
  triesOf,
} from "./calibrateModel.js";
import { HoldStep } from "./HoldStep.jsx";
import { ResultCard } from "./ResultCard.jsx";
import { StartTest } from "./StartTest.jsx";
import { StepLine } from "./StepLine.jsx";

/* Mounted for one step only, so that a hold and its error end with the step. */
function HeldStep(props) {
  const hold = useHold();
  return <HoldStep hold={hold} {...props} />;
}

function PersonAction({ run, test, step, down }) {
  const { run: act, busy, error } = useAction();
  const send = (command, more) => act(() => sendTestCommand(run.run_id, test.test_id, { command, step: run.now.step, ...more }));
  return (
    <PersonStep
      busy={busy}
      disabled={down}
      error={error}
      hint="Can't skips this test and the tests that need it."
      onCannot={() => send("cannot")}
      onDone={() => send("done")}
      title="A person must do this"
      words={stepWords(step)}
    />
  );
}

/* What the person at the app does now for this test, or null. */
function NowAction({ run, test, status, name, down }) {
  const { state, waits_for, now } = run;
  if (state !== "calibrating") return null;
  const isNow = now?.test_id === test.test_id;
  const mayStart = isNow || testState(test, run) === "stopped";

  if (waits_for === "start_button" && mayStart) {
    const start = async (names) => {
      const by = await requireName();
      const problem = startProblem(test, { watcher: "", pilot: "", ...names, name: by });
      if (problem) throw new Error(problem);
      return sendTestCommand(run.run_id, test.test_id, { command: "start", ...names });
    };
    return <StartTest disabled={down} name={name} onStart={start} test={test} />;
  }
  const step = isNow ? test.steps[now.step - 1] : undefined;
  if (!step) return null;
  const key = `${run.run_id}-${test.test_id}-${now.step}`;
  if (waits_for === "person_step") return <PersonAction down={down} key={key} run={run} step={step} test={test} />;
  if (now.hold_button && !waits_for) {
    return <HeldStep blocked={holdProblem({ status, down })} key={now.hold_button} robotId={test.robot_id} run={run} step={step} />;
  }
  return null;
}

function RobotNow({ status }) {
  const now = useNow();
  return (
    <div aria-label="The robot now" className="grid grid-cols-3 gap-3" role="group">
      <Value field={status?.link} list="gateway:link_state" name="Link" now={now} />
      <Value field={status?.stop} list="gateway:stop_state" name="Stop" now={now} />
      <Value field={status?.mode} list="gateway:control_mode" name="Control" now={now} />
    </div>
  );
}

export function TestCard({ test, run, results, status, name, down = false }) {
  const state = testState(test, run);
  const chip = stateChip(state);
  const [newest, ...older] = triesOf(results, test.test_id);
  const says = newest || state === "now" ? null : testSays(test, run);

  return (
    <div className="space-y-4">
      <Card
        actions={
          <>
            <Chip title={chip.title} tone={chip.tone}>
              {chip.text}
            </Chip>
            <StopRobotButton robotId={test.robot_id} />
          </>
        }
        title={plainName(test.test_id)}
      >
        <div className="space-y-4">
          <p className="text-[15px] text-muted">{means("onboarding:test_kind", test.kind)}</p>
          {test.observer && <p className="text-[14px] text-muted">{test.observer} measures.</p>}
          {says && <p className="text-[15px]">{says}</p>}
          <ol aria-label="Steps" className="space-y-1.5">
            {test.steps.map((step, i) => (
              <StepLine key={i} state={stepState(i + 1, state, run, newest)} step={step} />
            ))}
          </ol>
          {test.skills.length > 0 && <p className="text-[14px] text-muted">If it fails, the robot loses: {skillNames(test.skills)}.</p>}
          {test.tier > 1 && state === "now" && <RobotNow status={status} />}
        </div>
      </Card>
      <NowAction down={down} name={name} run={run} status={status} test={test} />
      {newest && <ResultCard result={newest} skills={test.skills} />}
      {older.length > 0 && (
        <Fold count={older.length} title="Earlier tries">
          <div className="space-y-3">
            {/* Only the newest try counts, so an earlier one takes no skill away. */}
            {older.map((result) => (
              <ResultCard key={result.try} result={result} />
            ))}
          </div>
        </Fold>
      )}
    </div>
  );
}
