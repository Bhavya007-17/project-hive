// The last decision on a calibrated version: go live, run tests again, or reject.
import { useState } from "react";
import { sendFinal } from "../api/composer.js";
import { useAction } from "../api/useAction.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";
import { finalDecision, plainName, stateChip } from "./calibrateModel.js";

const HASH_SHOWN = "sha256:".length + 12;

function Tests({ run, chosen, onChange }) {
  // A deferred test waits for a robot that is not there, so it cannot run now.
  const tests = run.tests.filter((test) => test.result !== "deferred");
  const toggle = (id) => onChange(chosen.includes(id) ? chosen.filter((other) => other !== id) : [...chosen, id]);
  return (
    <fieldset className="space-y-1.5">
      <legend className="mb-1.5 text-[13px] font-medium text-muted">Tests that run again. Tests that need them run again too.</legend>
      {tests.map(({ test_id, result }) => (
        <label className="flex items-center gap-2 text-[15px]" key={test_id}>
          <input checked={chosen.includes(test_id)} className="size-4 accent-coral" onChange={() => toggle(test_id)} type="checkbox" />
          {plainName(test_id)}
          <span className="text-[13px] text-muted">{stateChip(result ?? "open").text}</span>
        </label>
      ))}
    </fieldset>
  );
}

export function FinalApproval({ run, versions, disabled = false, onStale }) {
  const [choice, setChoice] = useState(null);
  const [tests, setTests] = useState([]);
  const [says, setSays] = useState("");
  const { run: act, busy, error } = useAction();
  const off = disabled || run.state !== "approving";

  const send = (verdict) =>
    act(async () => {
      try {
        return await sendFinal(run.run_id, finalDecision({ versions, verdict, tests, says }));
      } catch (refused) {
        if (refused.code === "stale_hash") onStale?.();
        throw refused;
      }
    });
  const missing = choice === "test_again" && tests.length === 0 ? "Choose the tests that run again." : says.trim() ? null : "Give a reason.";

  return (
    <Card title="Final approval">
      <p className="text-[15px]">Your approval covers exactly {versions.length > 1 ? "these versions" : "this version"}. After it the robot may go live.</p>
      <ul className="mt-3 space-y-1 text-[15px]">
        {versions.map(({ robot_id, version, package_hash }) => (
          <li key={robot_id}>
            {robot_id}, version {version} <code className="font-mono text-[13px] text-muted" title={package_hash}>{package_hash.slice(0, HASH_SHOWN)}</code>
          </li>
        ))}
      </ul>
      {choice === null ? (
        <div className="mt-4 flex flex-wrap gap-3">
          <Button busy={busy} disabled={off} kind="primary" onClick={() => send("approve")}>
            {versions.length > 1 ? "Approve these versions" : `Approve version ${versions[0].version}`}
          </Button>
          <Button disabled={off || busy} onClick={() => setChoice("test_again")}>
            Test again
          </Button>
          <Button disabled={off || busy} onClick={() => setChoice("reject")}>
            Reject
          </Button>
        </div>
      ) : (
        <div className="mt-4 space-y-4">
          {choice === "test_again" && <Tests chosen={tests} onChange={setTests} run={run} />}
          {choice === "reject" && <p className="text-[15px]">This closes the run. The robot must be added again.</p>}
          <label className="grid gap-1.5 text-[13px] font-medium text-muted">
            Reason
            <textarea className="field" onChange={(event) => setSays(event.target.value)} rows={3} value={says} />
          </label>
          <div className="flex flex-wrap gap-3">
            <Button
              busy={busy}
              disabled={off || missing !== null}
              kind={choice === "reject" ? "danger" : "primary"}
              onClick={() => send(choice)}
              reason={missing}
            >
              {choice === "reject" ? "Reject and close the run" : "Run these tests again"}
            </Button>
            <Button disabled={busy} kind="quiet" onClick={() => setChoice(null)}>
              Back
            </Button>
          </div>
        </div>
      )}
      {error && (
        <div className="mt-3 space-y-2">
          <ActionError error={error} />
          {error.code === "stale_hash" && <p className="text-[14px]">The app loads the newest version. Look at it again before you decide.</p>}
        </div>
      )}
    </Card>
  );
}
