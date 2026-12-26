// @vitest-environment jsdom
// Tests the reader of the live map feed with a fake socket: protocol, reconnect, and one socket for all screens.
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { missionLines } from "../testing/fixtures.js";
import { getStore } from "./store.js";
import { createWorldClient, useBytes, useChannel, useChannels, useWorld } from "./world.js";

const sockets = [];

class FakeSocket {
  constructor(url, protocols) {
    Object.assign(this, { url, protocols, sent: [], closed: false });
    sockets.push(this);
  }

  send(text) {
    if (this.closed) throw new Error("The socket is closed.");
    this.sent.push(JSON.parse(text));
  }

  close() {
    this.closed = true;
  }

  // What the other side does.
  accept() {
    this.onopen?.();
  }

  text(message) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }

  bytes(subscription, payload, kind = 1) {
    const buffer = new ArrayBuffer(13 + payload.length);
    const view = new DataView(buffer);
    view.setUint8(0, kind);
    view.setUint32(1, subscription, true);
    new Uint8Array(buffer).set(payload, 13);
    this.onmessage?.({ data: buffer });
  }

  json(subscription, message) {
    this.bytes(subscription, new TextEncoder().encode(JSON.stringify(message)));
  }

  drop() {
    this.closed = true;
    this.onclose?.();
  }
}

const channel = (id, topic, encoding = "json") => ({ id, topic, encoding, schemaName: "some/Type", schema: "" });
const OBSERVATIONS = channel(4, "/hive/world/observations");
const CHANGES = channel(5, "/hive/world/changes");
const CAMERA = channel(7, "/drone_01/color", "protobuf");
const last = () => sockets.at(-1);
const subscriptionOf = (socket, channelId) =>
  socket.sent.flatMap((m) => m.subscriptions ?? []).findLast((s) => s.channelId === channelId)?.id;
const red = missionLines().find((line) => line.body?.observation_id === "o511").body;

beforeEach(() => {
  sockets.length = 0;
  vi.useFakeTimers();
});

describe("createWorldClient", () => {
  let client;
  let heard;

  beforeEach(() => {
    heard = [];
    const note = (name) => (...args) => heard.push([name, ...args]);
    client = createWorldClient({
      url: "ws://hive/ws/door2",
      WebSocket: FakeSocket,
      onOpen: note("open"),
      onDown: note("down"),
      onMessage: note("message"),
      onChannels: (list) => heard.push(["channels", list.map((c) => c.id)]),
    });
  });

  afterEach(() => client.close());

  it("speaks both names of the protocol and reads bytes as buffers", () => {
    expect(last()).toMatchObject({
      url: "ws://hive/ws/door2",
      protocols: ["foxglove.sdk.v1", "foxglove.websocket.v1"],
      binaryType: "arraybuffer",
    });
    last().accept();
    last().text({ op: "serverInfo", name: "door 2" });
    expect(heard).toEqual([["open"]]);
    expect(last().sent).toEqual([]);
  });

  it("subscribes only to the two world topics by itself", () => {
    last().text({ op: "advertise", channels: [OBSERVATIONS, CAMERA, CHANGES] });
    expect(last().sent.every((m) => m.op === "subscribe")).toBe(true);
    expect(last().sent.flatMap((m) => m.subscriptions.map((s) => s.channelId))).toEqual([4, 5]);
    last().json(subscriptionOf(last(), 5), { seq: 1 });
    expect(heard).toEqual([
      ["channels", [4, 7, 5]],
      ["message", CHANGES.topic, { seq: 1 }],
    ]);
  });

  it("does not subscribe to a world topic in another encoding", () => {
    last().text({ op: "advertise", channels: [channel(4, OBSERVATIONS.topic, "cdr")] });
    expect(last().sent).toEqual([]);
  });

  it("hands bytes to every listener over one subscription and ends it after the last one", () => {
    last().text({ op: "advertise", channels: [CAMERA] });
    const got = [[], []];
    const stops = got.map((list) => client.watch(7, (bytes) => list.push([...bytes])));
    expect(last().sent).toHaveLength(1);
    const id = subscriptionOf(last(), 7);
    last().bytes(id, [1, 2, 3]);
    last().bytes(id, [9], 2); // another kind of binary message
    last().bytes(id + 50, [9]); // nobody asked for it
    last().onmessage({ data: new ArrayBuffer(2) });
    expect(got).toEqual([[[1, 2, 3]], [[1, 2, 3]]]);
    stops[0]();
    stops[0]();
    expect(last().sent).toHaveLength(1);
    stops[1]();
    expect(last().sent.at(-1)).toEqual({ op: "unsubscribe", subscriptionIds: [id] });
  });

  it("watches nothing when the channel is not offered", () => {
    client.watch(99, () => {})();
    expect(last().sent).toEqual([]);
  });

  it("connects again after a second and subscribes again under the new channel numbers", () => {
    last().text({ op: "advertise", channels: [CAMERA] });
    const got = [];
    client.watch(7, (bytes) => got.push(bytes.length));
    last().drop();
    expect(heard.slice(-2)).toEqual([["down"], ["channels", []]]);
    vi.advanceTimersByTime(999);
    expect(sockets).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(sockets).toHaveLength(2);
    last().text({ op: "advertise", channels: [{ ...CAMERA, id: 31 }] });
    last().bytes(subscriptionOf(last(), 31), [1, 2]);
    expect(got).toEqual([2]);
  });

  it("subscribes again when a channel goes and comes back", () => {
    last().text({ op: "advertise", channels: [OBSERVATIONS] });
    last().text({ op: "unadvertise", channelIds: [4] });
    expect(heard.at(-1)).toEqual(["channels", []]);
    last().text({ op: "advertise", channels: [{ ...OBSERVATIONS, id: 8 }] });
    expect(subscriptionOf(last(), 8)).toBeDefined();
  });

  it("leaves no timer and no socket after close", () => {
    last().drop();
    client.close();
    vi.advanceTimersByTime(5000);
    expect(sockets).toHaveLength(1);
    expect(vi.getTimerCount()).toBe(0);
  });
});

describe("the hooks", () => {
  beforeEach(() => vi.stubGlobal("WebSocket", FakeSocket));
  afterEach(() => vi.unstubAllGlobals());

  const door = () => getStore().conn.door2;

  it("useWorld fills the world and tells the state of the connection", () => {
    const { result, unmount } = renderHook(() => useWorld());
    expect(last().url).toBe(`ws://${window.location.host}/ws/door2`);
    expect(door().up).toBeNull();
    act(() => {
      last().accept();
      last().text({ op: "advertise", channels: [OBSERVATIONS, CHANGES] });
      last().json(subscriptionOf(last(), 4), red);
    });
    expect(door().up).toBe(true);
    expect(result.current.objects.box_17.facts.color.value).toBe("red");
    act(() => last().json(subscriptionOf(last(), 5), { kind: "retracted", thing: "entity", name: "box_17", stored_at: red.stored_at + 1 }));
    expect(result.current.objects).toEqual({});

    act(() => last().drop());
    expect(door()).toEqual({ up: false, since: expect.any(Number) });
    const { since } = door();
    act(() => vi.advanceTimersByTime(1000));
    act(() => last().drop());
    expect(door().since).toBe(since);

    unmount();
    expect(door()).toEqual({ up: null, since: null });
    expect(vi.getTimerCount()).toBe(0);
  });

  it("one socket serves all screens and closes with the last one", () => {
    const first = renderHook(() => useWorld());
    const second = renderHook(() => useChannels());
    expect(sockets).toHaveLength(1);
    act(() => last().text({ op: "advertise", channels: [CAMERA] }));
    expect(second.result.current).toEqual([{ id: 7, topic: CAMERA.topic, encoding: "protobuf", schemaName: "some/Type" }]);
    first.unmount();
    expect(last().closed).toBe(false);
    second.unmount();
    expect(last().closed).toBe(true);
    renderHook(() => useWorld());
    expect(sockets).toHaveLength(2);
  });

  it("useChannel gives the last message of its topic only", () => {
    const speed = channel(11, "/rover_01/speed");
    const grip = channel(12, "/rover_01/grip");
    const { result, rerender } = renderHook(({ topic }) => useChannel(topic), { initialProps: { topic: speed.topic } });
    expect(result.current).toBeNull();
    act(() => last().text({ op: "advertise", channels: [speed, grip] }));
    act(() => last().json(subscriptionOf(last(), 11), { v: 1 }));
    act(() => last().json(subscriptionOf(last(), 11), { v: 2 }));
    expect(result.current).toEqual({ v: 2 });
    rerender({ topic: grip.topic });
    expect(result.current).toBeNull();
    expect(last().sent.at(-2).op).toBe("unsubscribe");
    act(() => last().json(subscriptionOf(last(), 12), { gap: 3 }));
    expect(result.current).toEqual({ gap: 3 });
  });

  it("useBytes subscribes only while it is on screen and calls the newest function", () => {
    const got = [];
    const { result, rerender, unmount } = renderHook(({ name }) => useBytes(CAMERA.topic, (b) => got.push([name, b.length])), {
      initialProps: { name: "first" },
    });
    renderHook(() => useWorld());
    expect(result.current).toEqual({ offered: false });
    act(() => last().text({ op: "advertise", channels: [CAMERA] }));
    expect(result.current).toEqual({ offered: true });
    rerender({ name: "second" });
    act(() => last().bytes(subscriptionOf(last(), 7), [1, 2, 3]));
    expect(got).toEqual([["second", 3]]);
    unmount();
    expect(last().sent.at(-1).op).toBe("unsubscribe");
  });
});
