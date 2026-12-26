// A button that works only while it is held. Every way of letting go ends the hold: pointer, key, focus, disabled, removed.
import { useEffect, useRef } from "react";

const LOOK = "btn btn-secondary data-[pressed=true]:border-coral data-[pressed=true]:text-coral";
const NO_TOUCH_GESTURES = { touchAction: "none", userSelect: "none", WebkitUserSelect: "none", WebkitTouchCallout: "none" };

export function HoldButton({ label, icon, enabled, reason, active, onPress, onRelease, className = "", title, ...rest }) {
  const heldBy = useRef(null);
  const release = useRef(onRelease);
  release.current = onRelease;

  const letGo = () => {
    if (heldBy.current === null) return;
    heldBy.current = null;
    release.current();
  };
  const last = useRef(letGo);
  last.current = letGo;

  // A disabled button gets no pointerup from the browser.
  useEffect(() => {
    if (!enabled) last.current();
  }, [enabled]);
  useEffect(() => () => last.current(), []);

  function onPointerDown(event) {
    if (heldBy.current !== null) {
      letGo();
      return;
    }
    const secondFinger = event.pointerType === "touch" && !event.isPrimary;
    if (!enabled || event.button > 0 || secondFinger) return;
    try {
      event.currentTarget.setPointerCapture?.(event.pointerId);
    } catch {
      return; // The pointer is gone already, so nobody would report that it was let go.
    }
    heldBy.current = event.pointerId;
    onPress();
  }

  function onPointerMove(event) {
    // With a second mouse button down the browser sends no pointerup for the first one.
    if (heldBy.current === event.pointerId && (event.buttons & 1) === 0) letGo();
  }

  function onKeyDown(event) {
    if (event.key === " ") {
      event.preventDefault();
      letGo();
      return;
    }
    if (event.key !== "Enter") {
      // The browser may not report the release of Enter while another key is down.
      if (heldBy.current === "Enter") letGo();
      return;
    }
    event.preventDefault();
    if (event.repeat || !enabled || event.ctrlKey || event.metaKey || event.altKey) return;
    if (heldBy.current !== null) {
      letGo();
      return;
    }
    heldBy.current = "Enter";
    onPress();
  }

  function onKeyUp(event) {
    if (event.key === "Enter" && heldBy.current === "Enter") letGo();
  }

  return (
    <button
      type="button"
      {...rest}
      aria-pressed={Boolean(active)}
      className={`${LOOK} ${className}`}
      data-pressed={Boolean(active)}
      disabled={!enabled}
      onBlur={letGo}
      onContextMenu={(event) => event.preventDefault()}
      onKeyDown={onKeyDown}
      onKeyUp={onKeyUp}
      onLostPointerCapture={letGo}
      onPointerCancel={letGo}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={letGo}
      style={NO_TOUCH_GESTURES}
      title={enabled ? title : (reason ?? undefined)}
    >
      {icon}
      <span>{label}</span>
    </button>
  );
}
