// Asks for the operator's name: when a window opens, whenever an action waits for it, and to change it.
import { useEffect, useId, useRef, useState } from "react";
import { getName, setName, useNameAsked } from "../api/session.js";
import { Button } from "../ui/Button.jsx";
import { Dialog } from "../ui/Dialog.jsx";

const permissionNow = () => (typeof Notification === "undefined" ? "denied" : Notification.permission);

const SAYS = {
  granted: "Notifications are on.",
  denied: "Notifications are off in this browser. The bell still shows what waits for you.",
};

/* A browser shows its own question only after a click, so the button stands where every operator comes by. */
function Notifications() {
  const [permission, setPermission] = useState(permissionNow);
  return (
    <div className="mt-5 border-t border-line pt-4">
      {permission === "default" ? (
        <>
          <p className="mb-2 text-[14px] text-muted">Hive can call you when it needs an answer.</p>
          <Button onClick={async () => setPermission(await Notification.requestPermission())}>Allow notifications</Button>
        </>
      ) : (
        <p className="text-[14px] text-muted">{SAYS[permission]}</p>
      )}
    </div>
  );
}

function NameBox({ onClose, required }) {
  const [value, setValue] = useState(() => getName() ?? "");
  const field = useRef(null);
  const id = useId();
  const empty = value.trim() === "";

  // The dialog takes the focus when it opens. This runs after it.
  useEffect(() => field.current?.focus(), []);

  function submit(event) {
    event.preventDefault();
    if (empty) return;
    setName(value);
    onClose?.();
  }

  return (
    <Dialog onClose={required ? undefined : onClose} title="Who is at the controls?">
      <form onSubmit={submit}>
        <label className="block font-medium" htmlFor={id}>
          Your name
        </label>
        <input
          aria-describedby={`${id}-hint`}
          autoComplete="name"
          className="field mt-2 w-full px-3"
          id={id}
          maxLength={60}
          onChange={(event) => setValue(event.target.value)}
          ref={field}
          value={value}
        />
        <p className="mb-4 mt-2 text-[14px] text-muted" id={`${id}-hint`}>
          Your name goes on approvals, re-arms and hand-backs. It is a label, not a login.
        </p>
        <Button disabled={empty} kind="primary" reason="Type your name first." type="submit">
          Go on
        </Button>
      </form>
      <Notifications />
    </Dialog>
  );
}

export function NameDialog({ open = false, onClose }) {
  const asked = useNameAsked();
  return asked || open ? <NameBox onClose={onClose} required={asked} /> : null;
}
