// The held button of this window: one runner for all screens, and every way of letting go ends the hold.
import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";
import { beaconHold, postHold } from "../api/gateway.js";
import { getName, requireName } from "../api/session.js";
import { noteRefusal } from "../fleet/fleetModel.js";
import { onStop } from "../stop/useStop.js";
import { createHoldRunner } from "./holdRunner.js";

const NOTHING = { robotId: null, held: null, error: null };
let view = NOTHING;
const listeners = new Set();

function show(next) {
  view = next;
  for (const fn of [...listeners]) fn();
}

function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

function onChange({ robotId, button, state, error }) {
  if (state === "refused") noteRefusal(robotId, error);
  const down = state === "pressing" || state === "held";
  show({ robotId, held: down ? { robotId, button } : null, error });
}

const runner = createHoldRunner({ send: postHold, beacon: beaconHold, onChange });

/* pointerdown is here for a second finger: it ends the hold, wherever it lands. The button that starts a hold
   gets its own pointerdown after this one, so it does not end itself. */
const POINTER_EVENTS = ["pointerdown", "pointerup", "pointercancel"];

export function useHold() {
  const { robotId, held, error } = useSyncExternalStore(subscribe, () => view);
  const mounted = useRef(false);

  useEffect(() => {
    const letGo = () => runner.release();
    const onVisibility = () => document.visibilityState === "hidden" && letGo();
    const onPageHide = () => runner.leave();
    // Not in the capture phase: there the window would also hear each element that loses the focus.
    window.addEventListener("blur", letGo);
    for (const name of POINTER_EVENTS) window.addEventListener(name, letGo, true);
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("pagehide", onPageHide);
    const noStop = onStop(letGo);
    mounted.current = true;
    return () => {
      mounted.current = false;
      window.removeEventListener("blur", letGo);
      for (const name of POINTER_EVENTS) window.removeEventListener(name, letGo, true);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pagehide", onPageHide);
      noStop();
      letGo();
      show(NOTHING);
    };
  }, []);

  const press = useCallback((robot, button) => {
    // Without the listeners above nothing would end the hold.
    if (!mounted.current || document.visibilityState === "hidden") return;
    const name = getName();
    if (!name) {
      // Asks for the name only. The robot must not start when nobody holds the button any more.
      requireName();
      return;
    }
    runner.press(robot, button, name);
  }, []);

  const release = useCallback(() => runner.release(), []);

  // robotId says which robot the error is about.
  return { robotId, held, error, press, release };
}
