// Plays the lines of a script against a clock, and stops at each line that a person has to do.
import { answerTo } from "./script.mjs";

const REARM = /^POST \/api\/gw\/[^/]+\/rearm$/;
const STOP = /^POST \/api\/gw\/[^/]+\/stop$/;
const RESUME = /^POST \/api\/exec\/mission\/resume$/;

export function createPlayer({ lines, epoch, speed = 10, at = 0, onLine, onWait = () => {}, onEnd = () => {} }) {
  const done = new Set(); // lines that were played before their turn
  let next = 0;
  let clock = Math.max(0, at); // mission seconds at the moment "since"
  let since = null; // real milliseconds; null while the clock stands
  let timer = null;
  let waits = null;
  let paused = true;
  let over = false;

  const seconds = () => {
    if (since === null) return clock;
    const limit = lines[next]?.t ?? Infinity;
    return Math.min(clock + ((performance.now() - since) / 1000) * speed, limit);
  };

  function stopClock() {
    clock = seconds();
    since = null;
    clearTimeout(timer);
    clearImmediate(timer);
    timer = null;
  }

  function skipDone() {
    while (done.has(next)) next += 1;
  }

  // Plays the line at "next" now, whatever the clock says.
  function play(extra = {}) {
    const line = lines[next];
    next += 1;
    clock = Math.max(clock, line.t);
    onLine(line, extra);
    skipDone();
  }

  function schedule() {
    if (paused || over || timer !== null || waits) return;
    if (next >= lines.length) {
      over = true;
      onEnd();
      return;
    }
    if (speed === 0) {
      timer = setImmediate(arrive);
      return;
    }
    since = performance.now();
    timer = setTimeout(arrive, Math.max(0, ((lines[next].t - clock) / speed) * 1000));
  }

  function arrive() {
    stopClock();
    clock = Math.max(clock, lines[next].t);
    // Lines of the same moment go out together, because a timer for each would make them late.
    do {
      if (lines[next].person) {
        waits = lines[next];
        onWait(waits);
        return;
      }
      play();
    } while (speed !== 0 && !paused && next < lines.length && lines[next].t <= clock);
    schedule();
  }

  const nextPerson = (from) => lines.findIndex((line, i) => i >= from && line.person && !done.has(i));

  function find(carrier) {
    const first = nextPerson(next);
    if (!paused && (first === -1 || lines[first].carrier === carrier)) return { index: first, early: false };
    // The app sends the three stops at once, and a person re-arms the robots in any order, also while the script stands.
    const goesOn = REARM.test(carrier)
      ? (line) => !RESUME.test(line.carrier)
      : (line) => STOP.test(carrier) && STOP.test(line.carrier);
    for (let i = first; i !== -1 && goesOn(lines[i]); i = nextPerson(i + 1)) {
      if (lines[i].carrier === carrier) return { index: i, early: true };
    }
    return { index: -1 };
  }

  // Does a person line with the body the app sent. Returns { line, answer } or null when the script has no such line now.
  function accept(method, path, body) {
    const { index, early } = find(`${method} ${path}`);
    if (index === -1 || over) return null;
    const answer = answerTo(lines, index);
    if (early) {
      done.add(index);
      if (waits === lines[index]) waits = null;
      onLine(lines[index], { body, early });
    } else {
      stopClock();
      waits = null;
      while (next < index) play();
      play({ body });
      while (answer !== -1 && next <= answer && !lines[next].person) play();
    }
    if (answer >= next && !done.has(answer)) {
      done.add(answer);
      onLine(lines[answer], { early: true });
    }
    skipDone();
    schedule();
    return { line: lines[index], answer: lines[answer] ?? null };
  }

  return {
    start() {
      while (next < lines.length && lines[next].t < at) play({ body: lines[next].body, byScript: true });
      paused = false;
      schedule();
    },
    pause() {
      stopClock();
      paused = true;
    },
    resume() {
      paused = false;
      schedule();
    },
    waiting: () => waits,
    accept,
    now: () => epoch + seconds(),
    close() {
      stopClock();
      paused = true;
      over = true;
    },
  };
}

const GIVE_UP_MS = 5000;

/**
 * Does the person lines in place of a person, for tests and for the start of a demo.
 * waitingFor(): the line that waits, or null. send(line): does it. state(): the served mission state.
 * Call look() after each played line and each wait.
 */
export function createPerson({ waitingFor, send, state }) {
  const looks = new Set();

  function until(test, what) {
    return new Promise((resolve, reject) => {
      const end = (act, value) => {
        clearTimeout(timer);
        looks.delete(look);
        act(value);
      };
      const timer = setTimeout(() => end(reject, new Error(`${what} did not come within ${GIVE_UP_MS / 1000} s.`)), GIVE_UP_MS);
      const look = () => test() && end(resolve);
      looks.add(look);
      look();
    });
  }

  async function person() {
    await until(waitingFor, "A line for a person");
    await send(waitingFor());
  }

  async function runTo(test) {
    let there = false;
    // A state can come and go while a request is still on its way.
    const look = () => void (there ||= Boolean(test(state())));
    looks.add(look);
    look();
    try {
      while (!there) {
        await until(() => there || waitingFor(), "The state of the test");
        if (!there) await person();
      }
    } finally {
      looks.delete(look);
    }
  }

  return { person, runTo, look: () => looks.forEach((look) => look()) };
}
