// Asks once more before pictures of the lab go to Google, and gives back who agreed and when.
import { useState } from "react";
import { requireName, useName } from "../api/session.js";
import { serverNow } from "../api/time.js";
import { Button } from "../ui/Button.jsx";
import { Dialog } from "../ui/Dialog.jsx";

export function ConsentDialog({ onYes, onClose }) {
  const [told, setTold] = useState(false);
  const name = useName();

  async function agree() {
    const by = await requireName();
    onYes({ by, at: serverNow() });
  }

  return (
    <Dialog
      actions={
        <>
          <Button kind="quiet" onClick={onClose}>
            Cancel
          </Button>
          <Button disabled={!told} kind="primary" onClick={agree} reason="First tell the people in the lab.">
            Allow pictures to Google
          </Button>
        </>
      }
      onClose={onClose}
      title="Send lab pictures to Google?"
      tone="warn"
    >
      <p>Pictures of the lab go to Google when this model is used. People can be in them.</p>
      <label className="mt-4 flex items-start gap-3">
        <input checked={told} className="mt-1 size-4 flex-none" onChange={(event) => setTold(event.target.checked)} type="checkbox" />
        <span>The people in the lab have been told and have agreed.</span>
      </label>
      <p className="mt-4 text-[14px] text-muted">
        {name ? `Hive records your name, ${name}, and the time.` : "Hive records your name and the time."} You can take the consent back on this page.
      </p>
    </Dialog>
  );
}
