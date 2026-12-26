// The live map feed over a real socket on the loopback address, read with the socket of Node.
import http from "node:http";
import net from "node:net";
import { afterEach, beforeEach, expect, it } from "vitest";
import { readCompressedImage } from "../src/api/camera.js";
import { createDoor2 } from "./door2.mjs";
import { GRAY_JPEG } from "./script.mjs";

const PROTOCOLS = ["foxglove.sdk.v1", "foxglove.websocket.v1"];
const OBSERVATIONS = "/hive/world/observations";
const CHANGES = "/hive/world/changes";
const CAMERA = "/rover_01/wrist/image_raw/compressed";

let server;
let door2;
let no;
let sockets;

beforeEach(async () => {
  no = null;
  sockets = [];
  server = http.createServer();
  door2 = createDoor2({ server, refusal: () => no });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
});

afterEach(async () => {
  sockets.forEach((socket) => socket.close());
  door2.close();
  server.closeAllConnections();
  await new Promise((resolve) => server.close(resolve));
});

// next(): the next message. Text comes as an object, data as { id, at, payload }.
async function connect(protocols = PROTOCOLS, path = "/ws/door2") {
  const socket = new WebSocket(`ws://127.0.0.1:${server.address().port}${path}`, protocols);
  socket.binaryType = "arraybuffer";
  sockets.push(socket);
  const come = [];
  const waiting = [];
  socket.onmessage = ({ data }) => {
    let message;
    if (typeof data === "string") message = JSON.parse(data);
    else {
      const view = new DataView(data);
      expect(view.getUint8(0)).toBe(1);
      message = { id: view.getUint32(1, true), at: view.getBigUint64(5, true), payload: Buffer.from(data, 13) };
    }
    if (waiting.length) waiting.shift()(message);
    else come.push(message);
  };
  await new Promise((resolve, reject) => {
    socket.onopen = resolve;
    socket.onclose = () => reject(new Error("closed"));
  });
  return {
    socket,
    closed: new Promise((resolve) => void (socket.onclose = resolve)),
    next: () => (come.length ? Promise.resolve(come.shift()) : new Promise((resolve) => waiting.push(resolve))),
    send: (message) => socket.send(JSON.stringify(message)),
  };
}

const json = ({ payload }) => JSON.parse(payload.toString("utf8"));

async function subscribe(client, topic, id) {
  let channel;
  while (!channel) channel = (await client.next()).channels?.find((c) => c.topic === topic);
  client.send({ op: "subscribe", subscriptions: [{ id, channelId: channel.id }] });
  return channel;
}

it("greets with its name and offers the two topics of the shared picture", async () => {
  const client = await connect();
  expect(client.socket.protocol).toBe("foxglove.sdk.v1");
  expect(await client.next()).toMatchObject({ op: "serverInfo", name: "Hive play server" });
  const { op, channels } = await client.next();
  expect(op).toBe("advertise");
  expect(channels.map(({ topic, encoding }) => [topic, encoding])).toEqual([[OBSERVATIONS, "json"], [CHANGES, "json"]]);
});

it("takes the older name of the protocol, and no other", async () => {
  expect((await connect(["foxglove.websocket.v1"])).socket.protocol).toBe("foxglove.websocket.v1");
  await expect(connect(["chat"])).rejects.toThrow("closed");
  await expect(connect(PROTOCOLS, "/ws/other")).rejects.toThrow("closed");
});

it("takes nobody who may not use the server", async () => {
  no = "403 Forbidden";
  await expect(connect()).rejects.toThrow("closed");
});

it("sends a message to whoever subscribed, with the time in nanoseconds", async () => {
  const client = await connect();
  await subscribe(client, CHANGES, 7);
  client.send({ op: "ping" }); // unknown words are passed over
  door2.send(CHANGES, { subject: "box_17", property: "color" }, 1798113600.25);
  const message = await client.next();
  expect(message).toMatchObject({ id: 7, at: 1798113600250000000n });
  expect(json(message)).toEqual({ subject: "box_17", property: "color" });
});

it("gives a new window the newest message about each thing", async () => {
  door2.send(CHANGES, { subject: "box_17", property: "color", value: "gray" }, 1);
  door2.send(CHANGES, { subject: "box_17", property: "place", value: "floor" }, 2);
  door2.send(CHANGES, { subject: "box_17", property: "color", value: "red" }, 3);
  door2.send("/hive/other", { subject: "box_17" }, 4);
  const client = await connect();
  await subscribe(client, CHANGES, 1);
  expect(json(await client.next())).toMatchObject({ property: "place" });
  expect(json(await client.next())).toMatchObject({ property: "color", value: "red" });
});

it("sends nothing more after an unsubscribe", async () => {
  const client = await connect();
  const { id } = await subscribe(client, CHANGES, 1);
  door2.send(CHANGES, { subject: "a" }, 1);
  await client.next();
  client.send({ op: "unsubscribe", subscriptionIds: [1] });
  client.send({ op: "subscribe", subscriptions: [{ id: 2, channelId: id }] });
  expect((await client.next()).id).toBe(2);
  door2.send(CHANGES, { subject: "b" }, 2);
  expect(await client.next()).toMatchObject({ id: 2 });
});

it("offers a camera later on, and sends the gray picture in the form the app reads", async () => {
  const client = await connect();
  door2.addCamera(CAMERA, GRAY_JPEG, () => 1798113600.5);
  expect(await subscribe(client, CAMERA, 3)).toMatchObject({ encoding: "protobuf", schemaName: "foxglove.CompressedImage" });
  const { payload } = await client.next();
  const picture = readCompressedImage(new Uint8Array(payload));
  expect(picture).toMatchObject({ at: 1798113600.5, format: "jpeg" });
  expect(Buffer.from(picture.jpeg).equals(GRAY_JPEG)).toBe(true);
});

it("reads long messages and messages that come in pieces", async () => {
  const raw = net.connect(server.address().port, "127.0.0.1");
  const text = JSON.stringify({ op: "subscribe", subscriptions: [{ id: 5, channelId: 2 }], more: "x".repeat(300) });
  const mask = Buffer.from([1, 2, 3, 4]);
  const head = Buffer.from([0x81, 0x80 | 126, text.length >> 8, text.length & 255]);
  const bytes = Buffer.concat([head, mask, Buffer.from(text).map((byte, i) => byte ^ mask[i % 4])]);
  door2.send(CHANGES, { subject: "box_17" }, 1);
  const got = new Promise((resolve) => {
    let all = "";
    raw.on("data", (part) => {
      if (!all) {
        raw.write(bytes.subarray(0, 100));
        setImmediate(() => raw.write(bytes.subarray(100)));
      }
      all += part.toString("latin1");
      if (all.includes('{"subject":"box_17"}')) resolve(true);
    });
  });
  const lines = ["GET /ws/door2 HTTP/1.1", "Host: x", "Upgrade: websocket", "Connection: Upgrade", "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ=="];
  raw.write([...lines, "Sec-WebSocket-Protocol: foxglove.sdk.v1", "", ""].join("\r\n"));
  expect(await got).toBe(true);
  raw.destroy();
});

it("drops a client that sends something else, and all of them on request", async () => {
  const wrong = await connect();
  wrong.socket.send("not json");
  await wrong.closed;
  const other = await connect();
  door2.dropAll();
  await other.closed;
  expect((await connect()).socket.readyState).toBe(WebSocket.OPEN);
});
