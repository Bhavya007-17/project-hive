// Ties one window to the shared worker: writes its slices into the store and tells it what this window needs.
import { useEffect } from "react";
import { makeId } from "./ids.js";
import { addPlan, mergeMission } from "./merge.js";
import { getStore, setSlices } from "./store.js";
import { noteServerTime, serverNow } from "./time.js";

export class NoSharedWorker extends Error {
  constructor() {
    super("This browser has no shared workers.");
    this.name = "NoSharedWorker";
  }
}

const nothing = { publishMission() {}, wantComposer() {}, reload() {}, close() {} };
let current = nothing;
let composerUsers = 0;

export const getClient = () => current;

function openWorker() {
  if (typeof globalThis.SharedWorker !== "function") throw new NoSharedWorker();
  const worker = new SharedWorker(new URL("./worker.js", import.meta.url), { type: "module", name: "hive" });
  worker.onerror = () => {
    // Nothing feeds the store then. Without this every screen would say "loading" for ever.
    const down = { up: false, since: serverNow() };
    setSlices({ conn: { ...getStore().conn, exec: down, fleet: down, composer: down } });
  };
  return worker.port;
}

function take({ slices, fleetAge = 0 }) {
  const patch = { ...slices };
  // Door 2 is the socket of this window. The worker knows nothing about it.
  if (patch.conn) patch.conn = { ...patch.conn, door2: getStore().conn.door2 };
  if (patch.mission) patch.mission = mergeMission(getStore().mission, patch.mission);
  if (patch.fleet) noteServerTime(patch.fleet.sent_at + fleetAge);
  setSlices(patch);
}

export function startClient(port = openWorker()) {
  current.close();
  const id = makeId("window");
  let present = false;

  function enter() {
    if (present) return;
    present = true;
    port.postMessage({ type: "hello", id });
    if (composerUsers > 0) port.postMessage({ type: "composer", on: true });
  }

  function leave() {
    if (!present) return;
    present = false;
    port.postMessage({ type: "bye", id });
  }

  port.onmessage = (event) => {
    if (event.data?.type === "slices") take(event.data);
  };
  // A page that comes back from the browser's cache of pages says hello again.
  window.addEventListener("pageshow", enter);
  window.addEventListener("pagehide", leave);
  enter();

  const client = {
    publishMission(state) {
      const { mission, log, plans } = getStore();
      const next = mission !== null && mission.mission_id !== state.mission_id;
      setSlices({
        mission: mergeMission(mission, state),
        log: next ? [] : log,
        plans: addPlan(next ? [] : plans, state.plan),
      });
      port.postMessage({ type: "mission", state });
    },
    wantComposer: (on) => port.postMessage({ type: "composer", on }),
    reload: (what) => port.postMessage({ type: "reload", what }),
    close() {
      leave();
      port.onmessage = null;
      port.close?.();
      window.removeEventListener("pageshow", enter);
      window.removeEventListener("pagehide", leave);
      if (current === client) current = nothing;
    },
  };
  current = client;
  return client;
}

/** The worker asks the Composer once a second only while a screen that shows it is open. */
export function useComposerFeed() {
  useEffect(() => {
    composerUsers += 1;
    if (composerUsers === 1) current.wantComposer(true);
    return () => {
      composerUsers -= 1;
      if (composerUsers === 0) current.wantComposer(false);
    };
  }, []);
}
