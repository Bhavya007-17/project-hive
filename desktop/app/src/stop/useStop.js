// STOP ALL and "Stop this robot" for the whole window: starts the presses, follows the fleet status, and keeps the lines on screen.
// Nothing here goes to the Executive: it sees the closed latches in the gateways' feed.
import { useEffect, useSyncExternalStore } from "react";
import { GATEWAYS, postStop } from "../api/gateway.js";
import { getName } from "../api/session.js";
import { getStore, subscribe as subscribeStore } from "../api/store.js";
import { serverNow } from "../api/time.js";
import { startStop } from "./stopAll.js";

const UNANSWERED = new Set(["sending", "no_answer"]);

const viewers = new Set();
const stopListeners = new Set();
let presses = []; // newest first: { handle, at, title, robots: ids whose line this press shows, lines }
let view = null;
let unfollow = null;
let seen = { fleet: null, up: null };

function publish() {
  const [newest] = presses;
  view = newest
    ? {
        stopId: newest.handle.stopId,
        at: newest.at,
        title: newest.title,
        lines: presses.flatMap((press) => press.lines.filter((line) => press.robots.includes(line.robotId))),
      }
    : null;
  viewers.forEach((fn) => fn());
}

function follow({ fleet, conn }) {
  const { up } = conn.fleet;
  const went = up !== seen.up && up !== true;
  const status = fleet !== seen.fleet ? fleet : null;
  seen = { fleet, up };
  if (went) presses.forEach((press) => press.handle.onFleet(null));
  if (status) presses.forEach((press) => press.handle.onFleet(status));
}

/* A press for one robot must not end the sending to another robot that has not answered yet. */
function makeRoom(robots) {
  presses = presses.filter((press) => {
    press.robots = press.lines
      .filter((line) => press.robots.includes(line.robotId) && !robots.includes(line.robotId) && UNANSWERED.has(line.state))
      .map((line) => line.robotId);
    if (press.robots.length === 0) press.handle.cancel();
    return press.robots.length > 0;
  });
}

function press(robots, cause, title) {
  makeRoom(robots);
  const entry = { handle: null, at: serverNow(), title, robots, lines: [] };
  entry.handle = startStop({
    robots,
    cause,
    by: getName() ?? "not named",
    send: postStop,
    onChange: (lines) => {
      entry.lines = lines;
      if (entry.handle) publish();
    },
  });
  presses = [entry, ...presses];
  const { fleet, conn } = getStore();
  if (!unfollow) {
    seen = { fleet, up: conn.fleet.up };
    unfollow = subscribeStore(follow);
  }
  if (conn.fleet.up !== true) entry.handle.onFleet(null);
  publish();
  [...stopListeners].forEach((fn) => fn());
}

export const stopAll = () => press(GATEWAYS, "stop_all", "STOP ALL");
export const stopRobot = (robotId) => press([robotId], "robot_stop", `Stop ${robotId}`);

export function closeStopRun() {
  presses.forEach((entry) => entry.handle.cancel());
  presses = [];
  unfollow?.();
  unfollow = null;
  publish();
}

/* When the screens go away, only presses that some gateway has not answered go on. Nobody can read the lines of the others. */
function dropAnswered() {
  if (!presses.some((entry) => entry.lines.some((line) => UNANSWERED.has(line.state)))) closeStopRun();
}

export function onStop(fn) {
  stopListeners.add(fn);
  return () => stopListeners.delete(fn);
}

function subscribeView(fn) {
  viewers.add(fn);
  return () => viewers.delete(fn);
}

export const useStopRun = () => useSyncExternalStore(subscribeView, () => view, () => null);

export function useStopKey() {
  useEffect(() => {
    function onKeyDown(event) {
      if (event.key !== "Escape" || event.repeat) return;
      event.preventDefault();
      stopAll();
    }
    // Capture phase, so that no field or dialog can keep the key for itself.
    window.addEventListener("keydown", onKeyDown, true);
    return () => {
      window.removeEventListener("keydown", onKeyDown, true);
      dropAnswered();
    };
  }, []);
}
