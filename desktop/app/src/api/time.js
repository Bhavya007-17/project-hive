// The time of the services, not of the browser: ages stay right when the clocks differ.
import { useEffect, useState } from "react";

/* Less than this is the travel time of a message. The next tick of the clock takes it in. */
const JUMP_S = 1;

let offset = 0;
const watchers = new Set();

export function noteServerTime(at) {
  if (!Number.isFinite(at)) return;
  const before = offset;
  offset = at - Date.now() / 1000;
  // Without this every fresh value looks old until the next tick, when the two clocks differ.
  if (Math.abs(offset - before) > JUMP_S) watchers.forEach((fn) => fn());
}

export const serverNow = () => Date.now() / 1000 + offset;

export function useNow(everyMs = 1000) {
  const [now, setNow] = useState(serverNow);
  useEffect(() => {
    const update = () => setNow(serverNow());
    const id = setInterval(update, everyMs);
    watchers.add(update);
    return () => {
      clearInterval(id);
      watchers.delete(update);
    };
  }, [everyMs]);
  return now;
}
