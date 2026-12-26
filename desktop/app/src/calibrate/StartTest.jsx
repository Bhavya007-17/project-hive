// Starts a test. A test that moves a robot needs the names of the people who can stop it.
import { useState } from "react";
import { useAction } from "../api/useAction.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { startProblem } from "./calibrateModel.js";

const NAME_MAX = 60;

function NameField({ label, value, onChange }) {
  return (
    <label className="grid gap-1.5 text-[13px] font-medium text-muted">
      {label}
      <input autoComplete="off" className="field" maxLength={NAME_MAX} onChange={(event) => onChange(event.target.value)} type="text" value={value} />
    </label>
  );
}

export function StartTest({ test, onStart, name = null, disabled = false }) {
  const [watcher, setWatcher] = useState("");
  const [pilot, setPilot] = useState("");
  const { run, busy, error } = useAction();
  const moves = test.tier > 1;
  const problem = startProblem(test, { name, watcher, pilot });
  const names = { ...(moves && { watcher: watcher.trim() }), ...(test.pilot && { pilot: pilot.trim() }) };

  return (
    <div className="space-y-4">
      {(moves || test.pilot) && (
        <div className="grid gap-4 sm:grid-cols-2">
          {moves && <NameField label="Person at the physical stop" onChange={setWatcher} value={watcher} />}
          {test.pilot && <NameField label="Safety pilot with the radio" onChange={setPilot} value={pilot} />}
        </div>
      )}
      <Button busy={busy} disabled={disabled || problem !== null} kind="primary" onClick={() => run(() => onStart(names))} reason={problem}>
        {test.pilot ? "Pilot ready" : "Start test"}
      </Button>
      {error && <ActionError error={error} />}
    </div>
  );
}
