// Reads the live map feed (door 2) over one WebSocket per window, in the Foxglove protocol. It only reads, it never publishes.
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { getStore, setSlices, useSlice } from "./store.js";
import { serverNow } from "./time.js";
import { applyChange, applyObservation } from "./worldState.js";

// https://github.com/foxglove/ws-protocol/blob/main/docs/spec.md
const PROTOCOLS = ["foxglove.sdk.v1", "foxglove.websocket.v1"];
const MESSAGE_DATA = 1;
const HEADER_BYTES = 13; // 1 kind, 4 subscription, 8 time

const OBSERVATIONS = "/hive/world/observations";
const CHANGES = "/hive/world/changes";

/** onMessage(topic, message) gets the two world topics, onChannels(list) every change of the offered channels. */
export function createWorldClient({ url, WebSocket, onOpen, onDown, onMessage, onChannels, reconnectMs = 1000 }) {
  const channels = new Map(); // id -> channel
  const watched = new Map(); // topic -> { encoding, channelId, subscription, listeners }. It outlives a reconnect.
  const decoder = new TextDecoder();
  let socket = null;
  let timer = null;
  let lastSubscription = 0;

  const send = (message) => socket.send(JSON.stringify(message));
  const tellChannels = () => onChannels?.([...channels.values()]);

  function subscribe(watch, channel) {
    if (watch.subscription !== null || watch.encoding !== channel.encoding) return;
    lastSubscription += 1;
    watch.subscription = lastSubscription;
    watch.channelId = channel.id;
    send({ op: "subscribe", subscriptions: [{ id: watch.subscription, channelId: channel.id }] });
  }

  function listen(channel, onPayload) {
    const { topic, encoding } = channel;
    if (!watched.has(topic)) watched.set(topic, { encoding, channelId: null, subscription: null, listeners: new Set() });
    const watch = watched.get(topic);
    const listener = (payload) => onPayload(payload);
    watch.listeners.add(listener);
    subscribe(watch, channel);
    return () => {
      if (!watch.listeners.delete(listener) || watch.listeners.size > 0) return;
      watched.delete(topic);
      if (watch.subscription !== null) send({ op: "unsubscribe", subscriptionIds: [watch.subscription] });
    };
  }

  function advertise(list) {
    for (const { id, topic, encoding, schemaName } of list) {
      const channel = { id, topic, encoding, schemaName };
      channels.set(id, channel);
      if (watched.has(topic)) subscribe(watched.get(topic), channel);
      else if ((topic === OBSERVATIONS || topic === CHANGES) && encoding === "json") {
        listen(channel, (message) => onMessage?.(topic, message));
      }
    }
    tellChannels();
  }

  function unadvertise(ids) {
    for (const id of ids) channels.delete(id);
    for (const watch of watched.values()) if (ids.includes(watch.channelId)) watch.subscription = null;
    tellChannels();
  }

  function readBytes(buffer) {
    const view = new DataView(buffer);
    if (view.byteLength < HEADER_BYTES || view.getUint8(0) !== MESSAGE_DATA) return;
    const subscription = view.getUint32(1, true);
    const watch = [...watched.values()].find((w) => w.subscription === subscription);
    if (!watch) return;
    const bytes = new Uint8Array(buffer, HEADER_BYTES);
    const payload = watch.encoding === "json" ? JSON.parse(decoder.decode(bytes)) : bytes;
    for (const listener of [...watch.listeners]) listener(payload);
  }

  function readText(text) {
    const message = JSON.parse(text);
    if (message.op === "advertise") advertise(message.channels);
    if (message.op === "unadvertise") unadvertise(message.channelIds);
  }

  function open() {
    timer = null;
    socket = new WebSocket(url, PROTOCOLS);
    socket.binaryType = "arraybuffer";
    socket.onopen = () => onOpen?.();
    socket.onmessage = ({ data }) => (typeof data === "string" ? readText(data) : readBytes(data));
    socket.onclose = () => {
      channels.clear();
      for (const watch of watched.values()) watch.subscription = null;
      onDown?.();
      tellChannels();
      timer = setTimeout(open, reconnectMs);
    };
  }

  open();

  return {
    watch(channelId, onPayload) {
      const channel = channels.get(channelId);
      return channel ? listen(channel, onPayload) : () => {};
    },
    close() {
      clearTimeout(timer);
      for (const watch of watched.values()) watch.subscription = null;
      socket.onopen = null;
      socket.onmessage = null;
      socket.onclose = null;
      socket.close();
    },
  };
}

// ---- one client for all screens of this window

let client = null;
let users = 0;
let channelList = [];
const channelReaders = new Set();

function setChannels(list) {
  channelList = list;
  for (const fn of [...channelReaders]) fn();
}

function setDoor(up) {
  const { conn } = getStore();
  if (conn.door2.up === up) return;
  setSlices({ conn: { ...conn, door2: { up, since: up === null ? null : serverNow() } } });
}

function takeMessage(topic, message) {
  const { world } = getStore();
  setSlices({ world: topic === OBSERVATIONS ? applyObservation(world, message) : applyChange(world, message) });
}

function join() {
  users += 1;
  if (users === 1) {
    const scheme = window.location.protocol === "https:" ? "wss" : "ws";
    client = createWorldClient({
      url: `${scheme}://${window.location.host}/ws/door2`,
      WebSocket: window.WebSocket,
      onOpen: () => setDoor(true),
      onDown: () => setDoor(false),
      onMessage: takeMessage,
      onChannels: setChannels,
    });
  }
  return () => {
    users -= 1;
    if (users > 0) return;
    client.close();
    client = null;
    setChannels([]);
    setDoor(null);
  };
}

function readChannels(fn) {
  channelReaders.add(fn);
  return () => channelReaders.delete(fn);
}

export function useWorld() {
  useEffect(join, []);
  return useSlice("world");
}

export function useChannels() {
  useEffect(join, []);
  return useSyncExternalStore(readChannels, () => channelList);
}

/** The last message of a JSON channel, or null. */
export function useChannel(topic) {
  const channel = useChannels().find((c) => c.topic === topic && c.encoding === "json");
  const channelId = channel?.id;
  const [last, setLast] = useState({ topic: null, message: null });
  useEffect(() => {
    if (channelId === undefined) return undefined;
    return client.watch(channelId, (message) => setLast({ topic, message }));
  }, [topic, channelId]);
  return last.topic === topic ? last.message : null;
}

/** Hands every message of a channel that is not JSON to onBytes, as bytes. */
export function useBytes(topic, onBytes) {
  const channel = useChannels().find((c) => c.topic === topic && c.encoding !== "json");
  const channelId = channel?.id;
  const newest = useRef(onBytes);
  useEffect(() => {
    newest.current = onBytes;
  });
  useEffect(() => {
    if (channelId === undefined) return undefined;
    return client.watch(channelId, (bytes) => newest.current(bytes));
  }, [topic, channelId]);
  return { offered: channel !== undefined };
}
