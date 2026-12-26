// One stop press: sends the stop to every gateway at once, repeats it until each one answers, and works out one line per robot.
// "stopped" is only said after the robot's own gateway reported it, never because a request went out.
import { makeId } from "../api/ids.js";

export const RESEND_MS = 200;
export const RED_MS = 1000;
export const CONFIRM_MS = 5000;

const LINES = {
  sending: { text: "stop sent", tone: "warn" },
  no_answer: { text: "no answer, still sending. Use the physical stop.", tone: "danger" },
  answered: { text: "stop received", tone: "warn" },
  slow: { text: "stop received, not still yet", tone: "warn" },
  confirmed: { text: "stopped (confirmed)", tone: "live" },
  holding: { text: "hovers on the spot (confirmed)", tone: "live" },
  not_confirmed: { text: "not confirmed. Look at the robot.", tone: "danger" },
  no_view: { text: "stop received. The fleet service is down, so nobody can confirm it.", tone: "danger" },
};

/* robots: ids. send(robotId, body, { signal }) resolves with the hive.stop_answer/v1.
   onFleet(status) takes each new hive.fleet_status/v1; onFleet(null) says that the fleet stream is down. */
export function startStop({
  robots,
  cause,
  by,
  send,
  onChange,
  timers = { setTimeout, clearTimeout, now: () => performance.now() },
}) {
  // Taken out of the object: a browser refuses setTimeout when it is called as a method of something else.
  const { setTimeout: later, clearTimeout: forget, now } = timers;
  const stopId = makeId("stop");
  const body = { schema: "hive.stop_request/v1", stop_id: stopId, cause, by };
  const startedAt = now();
  const runs = robots.map((robotId) => ({ robotId, open: [], answeredAt: null, epoch: null, proof: null, moves: false }));
  let fleetDown = false;
  let ended = false;
  let timer = null;
  let shown = "";

  function stateOf(run) {
    if (run.answeredAt === null) return now() - startedAt < RED_MS ? "sending" : "no_answer";
    if (run.proof) return run.proof;
    if (run.moves) return "not_confirmed";
    const since = now() - run.answeredAt;
    if (since >= CONFIRM_MS) return fleetDown ? "no_view" : "not_confirmed";
    return since < RED_MS ? "answered" : "slow";
  }

  function report() {
    const states = runs.map(stateOf);
    const key = states.join();
    if (ended || key === shown) return;
    shown = key;
    onChange(runs.map((run, i) => ({ robotId: run.robotId, state: states[i], ...LINES[states[i]] })));
  }

  function answered(run, answer) {
    if (ended || run.answeredAt !== null || !Number.isInteger(answer?.latch_epoch)) return;
    run.answeredAt = now();
    run.epoch = answer.latch_epoch;
    run.open.splice(0).forEach((request) => request.abort());
    report();
  }

  function sendOne(run) {
    // Two open requests at most: the oldest stays, because a slow answer still counts; the newer one makes room.
    if (run.open.length > 1) run.open.pop().abort();
    const request = new AbortController();
    run.open.push(request);
    const close = () => {
      run.open = run.open.filter((other) => other !== request);
    };
    let sent;
    try {
      sent = Promise.resolve(send(run.robotId, body, { signal: request.signal }));
    } catch (error) {
      sent = Promise.reject(error);
    }
    sent.then(
      (answer) => {
        close();
        answered(run, answer);
      },
      close, // no answer: the next tick sends again
    );
  }

  const waits = (run) => run.answeredAt === null || (!run.proof && now() - run.answeredAt < CONFIRM_MS);

  function plan() {
    if (!ended && timer === null && runs.some(waits)) timer = later(tick, RESEND_MS);
  }

  function tick() {
    timer = null;
    runs.filter((run) => run.answeredAt === null).forEach(sendOne);
    report();
    plan();
  }

  function onFleet(status) {
    fleetDown = !status;
    for (const run of runs) {
      const robot = status?.robots?.find((entry) => entry.robot_id === run.robotId);
      // A status from before the answer, or about an earlier latch, proves nothing about this stop.
      if (!robot || run.answeredAt === null || !(robot.latch_epoch?.value >= run.epoch)) continue;
      const stop = robot.stop?.value;
      if (stop === "confirmed" || stop === "holding") run.proof = stop;
      if (stop === "not_held") run.proof = null;
      if (stop !== "none") run.moves = stop === "not_held";
    }
    report();
    plan();
  }

  function cancel() {
    ended = true;
    forget(timer);
    timer = null;
    runs.forEach((run) => run.open.splice(0).forEach((request) => request.abort()));
  }

  runs.forEach(sendOne);
  report();
  plan();
  return { stopId, onFleet, cancel };
}
