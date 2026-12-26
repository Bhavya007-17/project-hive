// The heart of the shared worker: one mission stream, one fleet stream and the Composer lists for all open windows.
import { addEvent, addPlan, mergeMission } from "./merge.js";

const FETCH_MS = 10000;

// A reconnect replays the whole log in one burst. Windows get it in a few messages, not in one per event.
const POST_MS = 20;

// Without a Composer tab only the header needs the runs, for its count of waiting items.
const IDLE_COMPOSER_MS = 10000;

const RUNS_WITH_RESULTS = ["calibrating", "suspended", "approving", "done"];

export function createHub({ fetch, EventSource, setTimeout, clearTimeout, reconnectMs, stateGapMs = 250, composerMs = 1000 }) {
  const untried = { up: null, since: null };
  let slices = {
    conn: { exec: untried, fleet: untried, composer: untried },
    mission: null,
    log: [],
    plans: [],
    fleet: null,
    robots: null,
    runs: null,
    results: {},
  };
  const windows = new Map(); // id -> { port, composer }, the oldest first
  const timers = new Map(); // name -> id of the one timer of that name
  const fetches = new Set();
  let closed = false;

  function later(name, ms, fn) {
    if (closed || timers.has(name)) return;
    const id = setTimeout(() => {
      timers.delete(name);
      fn();
    }, ms);
    timers.set(name, id);
  }

  function cancel(name) {
    if (timers.has(name)) clearTimeout(timers.get(name));
    timers.delete(name);
  }

  async function getJson(path) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), FETCH_MS);
    fetches.add(controller);
    try {
      const response = await fetch(path, { signal: controller.signal, headers: { accept: "application/json" } });
      if (!response.ok) throw new Error(`${path} answered ${response.status}`);
      return await response.json();
    } finally {
      clearTimeout(timer);
      fetches.delete(controller);
    }
  }

  // ---- windows

  let changed = new Set();
  let fleetAt = 0; // when the last fleet status came, by this computer's clock
  let serverOffset = 0; // seconds the services are ahead of this computer

  function post(id, names) {
    const patch = {};
    for (const name of names) patch[name] = slices[name];
    patch.windows = windows.size;
    patch.leader = windows.keys().next().value === id;
    const message = { type: "slices", slices: patch };
    // A window that opens later gets a status that is some seconds old. Without its age the window would set its clock back.
    if (patch.fleet) message.fleetAge = (Date.now() - fleetAt) / 1000;
    windows.get(id).port.postMessage(message);
  }

  function flush() {
    const names = changed;
    changed = new Set();
    for (const id of windows.keys()) post(id, names);
  }

  function set(patch) {
    slices = { ...slices, ...patch };
    for (const name of Object.keys(patch)) changed.add(name);
    later("post", POST_MS, flush);
  }

  function setConn(name, up) {
    if (slices.conn[name].up === up) return;
    const since = Date.now() / 1000 + serverOffset;
    set({ conn: { ...slices.conn, [name]: { up, since } } });
  }

  // ---- streams

  /** The browser's own reconnect is not used: it would repeat the old address with the old "after". */
  function openStream({ name, url, eventName, onEvent, onOpen }) {
    let source = null;
    function open() {
      cancel(name);
      source?.close();
      const mine = new EventSource(url());
      source = mine;
      mine.addEventListener("open", () => {
        if (source !== mine) return;
        setConn(name, true);
        onOpen?.();
      });
      mine.addEventListener(eventName, (event) => {
        if (source === mine) onEvent(JSON.parse(event.data));
      });
      mine.addEventListener("error", () => {
        if (source !== mine) return;
        mine.close();
        source = null;
        setConn(name, false);
        later(name, reconnectMs, open);
      });
    }
    open();
    return {
      reopen: open,
      close() {
        source?.close();
        source = null;
      },
    };
  }

  // ---- mission

  let missionStream = null;
  let logMission = null;
  let lastSeq = 0;
  let stateBusy = false;
  let stateAgain = false;
  let stateAt = -Infinity;

  function startLog(missionId, { reopen }) {
    logMission = missionId;
    lastSeq = 0;
    set({ log: [], plans: [] });
    if (reopen) missionStream?.reopen();
  }

  function takeState(state) {
    const missionId = state.mission_id ?? null;
    if (missionId !== logMission) startLog(missionId, { reopen: logMission !== null });
    const patch = { mission: mergeMission(slices.mission, state) };
    if (state.plan) patch.plans = addPlan(slices.plans, state.plan);
    set(patch);
  }

  async function fetchState() {
    stateBusy = true;
    stateAgain = false;
    stateAt = Date.now();
    const asked = logMission;
    const state = await getJson("/api/exec/state").catch(() => null);
    stateBusy = false;
    if (closed) return;
    // A mission that began while this answer was on its way: the answer may still show the one before.
    if (asked !== logMission) stateAgain = true;
    else if (state) takeState(state);
    if (stateAgain) wantState();
    // While the stream is down, its next "open" asks again.
    else if (!state && slices.conn.exec.up) later("state", reconnectMs, fetchState);
  }

  function wantState() {
    stateAgain = stateBusy;
    if (stateBusy || closed) return;
    const wait = stateAt + stateGapMs - Date.now();
    if (wait > 0) return void later("state", wait, fetchState);
    cancel("state");
    void fetchState();
  }

  function takeEvent(event) {
    if (event.mission_id !== logMission) {
      // A stream opened with the "after" of the mission before does not bring the first events of this one.
      const missed = event.seq > 1 && lastSeq > 0;
      startLog(event.mission_id, { reopen: missed });
      if (missed) return;
    }
    if (event.seq <= lastSeq) return;
    lastSeq = event.seq;
    set(addEvent(slices, event));
    wantState();
  }

  async function startMissionStream() {
    await fetchState();
    if (closed) return;
    missionStream = openStream({
      name: "exec",
      url: () => `/api/exec/events?after=${lastSeq}`,
      eventName: "log",
      onEvent: takeEvent,
      onOpen: wantState,
    });
  }

  // ---- Composer

  let composerBusy = false;
  let composerAgain = false;
  const finished = new Map(); // run that is over -> its results, read once

  async function readResults(runs) {
    const results = {};
    for (const run of runs) {
      if (!RUNS_WITH_RESULTS.includes(run.state)) continue;
      const id = run.run_id;
      results[id] = finished.get(id) ?? (await getJson(`/api/composer/runs/${encodeURIComponent(id)}/results`));
      if (run.state === "done") finished.set(id, results[id]);
    }
    return results;
  }

  function keep(patch) {
    const news = Object.entries(patch).filter(([name, value]) => JSON.stringify(slices[name]) !== JSON.stringify(value));
    if (news.length) set(Object.fromEntries(news));
  }

  async function askComposer() {
    composerAgain = composerBusy;
    if (composerBusy || closed) return;
    cancel("composer");
    composerBusy = true;
    const start = Date.now();
    try {
      const [runs, robots] = await Promise.all([getJson("/api/composer/runs"), getJson("/api/composer/robots")]);
      keep({ runs, robots });
      keep({ results: await readResults(runs) });
      setConn("composer", true);
    } catch {
      if (!closed) setConn("composer", false);
    }
    composerBusy = false;
    const watched = [...windows.values()].some((window) => window.composer);
    const next = composerAgain ? 0 : start + (watched ? composerMs : IDLE_COMPOSER_MS);
    later("composer", Math.max(0, next - Date.now()), askComposer);
  }

  // ---- messages from the windows

  function leave(id) {
    if (windows.delete(id)) later("post", POST_MS, flush);
  }

  function hear(port, { type, id, on, state, what }) {
    if (closed) return;
    if (type === "hello") {
      windows.set(id, { port, composer: false });
      post(id, Object.keys(slices));
      later("post", POST_MS, flush);
    }
    if (type === "bye") leave(id);
    if (type === "composer") {
      for (const window of windows.values()) if (window.port === port) window.composer = on;
      if (on) void askComposer();
    }
    if (type === "mission") takeState(state);
    if (type === "reload" && what === "mission") wantState();
    if (type === "reload" && what === "composer") void askComposer();
  }

  void startMissionStream();
  const fleetStream = openStream({
    name: "fleet",
    url: () => "/api/fleet/events",
    eventName: "fleet",
    onEvent(status) {
      fleetAt = Date.now();
      serverOffset = status.sent_at - fleetAt / 1000;
      set({ fleet: status });
    },
  });
  void askComposer();

  return {
    connect(port) {
      port.onmessage = (event) => hear(port, event.data);
      // A window that crashed says no bye. Browsers with the "close" event of ports still tell the hub.
      port.onclose = () => {
        for (const [id, window] of windows) if (window.port === port) leave(id);
      };
    },
    close() {
      closed = true;
      missionStream?.close();
      fleetStream.close();
      for (const name of [...timers.keys()]) cancel(name);
      for (const controller of fetches) controller.abort();
      windows.clear();
    },
  };
}
