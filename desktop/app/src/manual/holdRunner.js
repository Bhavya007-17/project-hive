// Runs one held button: sends the press, repeats it while it is held, and ends it once. No React in here.
import { makeId } from "../api/ids.js";
import { RequestError } from "../api/request.js";

export const KEEPALIVE_MS = 250;
const MAX_OPEN = 2;
const LOST_WORDS = "The gateway does not answer. The robot stops by itself within 0.5 s.";

/* Called through globalThis: a browser refuses setInterval as a method of another object. */
const pageTimers = {
  setInterval: (fn, ms) => globalThis.setInterval(fn, ms),
  clearInterval: (id) => globalThis.clearInterval(id),
};

export function createHoldRunner({ send, beacon, onChange, timers = pageTimers }) {
  let live = null;
  let releasing = null;
  let closed = false;

  const body = (hold, pressed) => ({
    schema: "hive.manual_hold/v1",
    hold_id: hold.id,
    by: hold.by,
    button: hold.button,
    pressed,
  });

  function say(hold, state, error = null) {
    hold.state = state;
    if (!closed) onChange({ robotId: hold.robotId, button: hold.button, state, error });
  }

  const post = async (hold, pressed, options) => send(hold.robotId, body(hold, pressed), options);

  function end(hold) {
    timers.clearInterval(hold.timer);
    live = null;
    // An open keep-alive must not reach the gateway after the release.
    hold.abort.abort();
  }

  const lost = (hold, error) =>
    error?.kind === "down" || !error?.words
      ? new RequestError({ kind: "down", status: error?.status ?? null, service: hold.robotId, words: LOST_WORDS })
      : error;

  async function sendRelease(hold) {
    releasing = hold;
    try {
      await post(hold, false, { keepalive: true });
    } catch (error) {
      // A refused release means that the hold is over already. No answer means that nobody confirmed the end.
      if (error?.kind !== "refused" && !live && releasing === hold && hold.state === "idle") say(hold, "lost", lost(hold, error));
    } finally {
      if (releasing === hold) releasing = null;
    }
  }

  function fail(hold, error) {
    end(hold);
    if (error?.kind === "refused") say(hold, "refused", error);
    else say(hold, "lost", lost(hold, error));
    // One lost or refused answer does not prove that the robot stands still, so the end is always sent.
    sendRelease(hold);
  }

  async function beat(hold) {
    if (hold.open >= MAX_OPEN) return;
    hold.open += 1;
    try {
      await post(hold, true, { signal: hold.abort.signal });
      if (live === hold && hold.state === "pressing") say(hold, "held");
    } catch (error) {
      if (live === hold) fail(hold, error);
    } finally {
      hold.open -= 1;
    }
  }

  function release() {
    const hold = live;
    if (!hold) return;
    end(hold);
    sendRelease(hold);
    say(hold, "idle");
  }

  function press(robotId, button, by) {
    if (closed) return;
    release();
    const hold = { id: makeId("hold"), robotId, button, by, open: 0, state: "pressing", abort: new AbortController(), timer: null };
    live = hold;
    hold.timer = timers.setInterval(() => beat(hold), KEEPALIVE_MS);
    beat(hold);
    say(hold, "pressing");
  }

  /* The page is going away. A release that has no answer yet may die with it, so it is sent again too. */
  function leave() {
    const hold = live ?? releasing;
    if (!hold) return;
    const wasLive = hold === live;
    if (wasLive) end(hold);
    beacon(hold.robotId, body(hold, false));
    if (wasLive) say(hold, "idle");
  }

  const current = () => (live ? { robotId: live.robotId, button: live.button, state: live.state } : null);

  function close() {
    release();
    closed = true;
  }

  return { press, release, leave, current, close };
}
