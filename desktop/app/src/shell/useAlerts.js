// Calls the person when something waits: tab title and count in every window, tone and browser notification only in the oldest one.
import { useEffect, useMemo, useRef, useState } from "react";
import { useSlice } from "../api/store.js";
import { useNow } from "../api/time.js";
import { fleetIsOld } from "../live/liveModel.js";
import { go } from "./route.js";
import { noteStops, waitingItems } from "./waitingItems.js";

const TITLE = "Hive";
const TONE_S = 0.2;
const TONE_HZ = 880;

const notificationsOff = () => typeof Notification === "undefined" || Notification.permission === "denied";

function playTone(audio) {
  const Audio = window.AudioContext;
  if (!Audio) return;
  audio.current ??= new Audio();
  const ctx = audio.current;
  // A browser keeps the sound asleep until the person has clicked somewhere on the page.
  if (ctx.state === "suspended") ctx.resume();
  const volume = ctx.createGain();
  volume.gain.setValueAtTime(0.2, ctx.currentTime);
  volume.gain.linearRampToValueAtTime(0, ctx.currentTime + TONE_S);
  volume.connect(ctx.destination);
  const tone = ctx.createOscillator();
  tone.frequency.value = TONE_HZ;
  tone.connect(volume);
  tone.start();
  tone.stop(ctx.currentTime + TONE_S);
}

function notify(item) {
  if (notificationsOff() || Notification.permission !== "granted") return null;
  try {
    const note = new Notification(item.title, { body: item.words, tag: item.id });
    note.onclick = () => {
      window.focus();
      go(...item.route);
      note.close();
    };
    return note;
  } catch {
    // Chrome on Android has the class, but refuses to make one from a page. The count and the tone still work.
    return null;
  }
}

/* The service that an item comes from. */
const sourceOf = (item) => (item.route[0] === "composer" ? "runs" : "mission");

export function useAlerts() {
  const mission = useSlice("mission");
  const runs = useSlice("runs");
  const fleet = useSlice("fleet");
  const plans = useSlice("plans");
  const log = useSlice("log");
  const now = useNow();
  const leader = useSlice("leader");

  const [stops, setStops] = useState({});
  const nextStops = noteStops(stops, { mission, fleet, plans });
  if (nextStops !== stops) setStops(nextStops);

  const items = useMemo(
    () => waitingItems({ mission, runs, fleet, plans, log, now, stops: nextStops }),
    [mission, runs, fleet, plans, log, now, nextStops],
  );

  // What a service already had when it answered for the first time raises the count, but makes no sound.
  const heard = useRef({ mission: false, runs: false });
  const known = useRef(new Set());
  const notes = useRef(new Map());
  const audio = useRef(null);
  const isOld = fleetIsOld(fleet, now);

  useEffect(() => {
    document.title = items.length ? `(${items.length}) ${TITLE}` : TITLE;
    const ids = new Set(items.map((item) => item.id));
    const fresh = items.filter((item) => !known.current.has(item.id) && heard.current[sourceOf(item)]);
    // Nobody hears a robot when the fleet status is old or its gateway is silent. It may be named again right after, which is no
    // new call. A mission that is held or over calls for nobody, so then its robots are forgotten.
    const unheard = (id) => isOld || fleet?.robots.find((robot) => id === `rearm-${robot.robot_id}`)?.stop.value === "unknown";
    if (mission?.state === "executing") [...known.current].filter((id) => id.startsWith("rearm-") && unheard(id)).forEach((id) => ids.add(id));
    known.current = ids;
    heard.current = { mission: mission !== null, runs: runs !== null };

    for (const [id, note] of notes.current) {
      if (ids.has(id)) continue;
      note.close();
      notes.current.delete(id);
    }
    if (!leader || fresh.length === 0) return;
    playTone(audio);
    for (const item of fresh) {
      const note = notify(item);
      if (note) notes.current.set(item.id, note);
    }
  }, [items, isOld, fleet, leader, mission, runs]);

  useEffect(
    () => () => {
      document.title = TITLE;
      audio.current?.close();
      audio.current = null;
    },
    [],
  );

  return { items, blocked: notificationsOff() };
}
