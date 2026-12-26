// The files hold several set-ups. A person picks the one the real robot runs.
import { useState } from "react";
import { sendRunCommand } from "../api/composer.js";
import { useAction } from "../api/useAction.js";
import { ActionError } from "../ui/ActionError.jsx";
import { Button } from "../ui/Button.jsx";
import { Card } from "../ui/Section.jsx";

export function SetupPicker({ run, down }) {
  const { run: act, busy, error, clear } = useAction();
  const [picked, setPicked] = useState(null);

  function pick(setupId) {
    setPicked(setupId);
    act(() => sendRunCommand(run.run_id, "pick_setup", { setupId }));
  }

  return (
    <Card title="Which set-up runs on the robot?">
      <p className="text-[14px] text-muted">The files hold several. Pick the one on the real robot. To change it later, add the robot again.</p>
      <ul className="mt-4 space-y-2">
        {(run.setups ?? []).map(({ setup_id, title }) => (
          <li key={setup_id}>
            <Button
              busy={busy && picked === setup_id}
              className="max-w-full whitespace-normal break-words py-2 text-left font-mono text-[14px]"
              disabled={busy || down}
              onClick={() => pick(setup_id)}
            >
              {title}
            </Button>
          </li>
        ))}
      </ul>
      {error && (
        <div className="mt-3">
          <ActionError error={error} onClose={clear} />
        </div>
      )}
    </Card>
  );
}
