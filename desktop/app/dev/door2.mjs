// A small WebSocket server that speaks the Foxglove protocol as far as the app reads it: the live map feed and the cameras.
import { createHash } from "node:crypto";

const PROTOCOLS = ["foxglove.sdk.v1", "foxglove.websocket.v1"];
const WORLD = ["/hive/world/observations", "/hive/world/changes"];
const ACCEPT = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"; // RFC 6455, section 1.3
const TEXT = 1;
const BINARY = 2;
const CLOSE = 8;
const PING = 9;
const PONG = 10;
const MAX_BYTES = 64 * 1024;
const PICTURE_MS = 500;

function frame(kind, payload) {
  const size = payload.length;
  const head = Buffer.alloc(size < 126 ? 2 : size < 65536 ? 4 : 10);
  head[0] = 0x80 | kind;
  head[1] = size < 126 ? size : size < 65536 ? 126 : 127;
  if (head.length === 4) head.writeUInt16BE(size, 2);
  if (head.length === 10) head.writeBigUInt64BE(BigInt(size), 2);
  return Buffer.concat([head, payload]);
}

// Cuts whole frames of a client off the front. null: the client breaks the rules.
function readFrames(bytes) {
  const frames = [];
  let rest = bytes;
  while (rest.length >= 2) {
    const small = rest[1] & 0x7f;
    const start = small === 126 ? 4 : 2;
    // A client must mask what it sends, and nothing the app sends is longer than 64 KB or comes in parts.
    if (small === 127 || (rest[1] & 0x80) === 0 || (rest[0] & 0x80) === 0) return null;
    if (rest.length < start) break;
    const size = small === 126 ? rest.readUInt16BE(2) : small;
    if (rest.length < start + 4 + size) break;
    const mask = rest.subarray(start, start + 4);
    const payload = Buffer.from(rest.subarray(start + 4, start + 4 + size)).map((byte, i) => byte ^ mask[i % 4]);
    frames.push({ kind: rest[0] & 0x0f, payload });
    rest = rest.subarray(start + 4 + size);
  }
  return { frames, rest };
}

function varint(value) {
  const bytes = [];
  let left = value;
  do {
    bytes.push((left % 128) + (left >= 128 ? 128 : 0));
    left = Math.floor(left / 128);
  } while (left > 0);
  return Buffer.from(bytes);
}

const field = (number, bytes) => Buffer.concat([varint(number * 8 + 2), varint(bytes.length), bytes]);

// foxglove.CompressedImage: 1 timestamp { 1 seconds, 2 nanos }, 2 data, 3 format, 4 frame_id.
function compressedImage(jpeg, at, frameId) {
  const seconds = Math.floor(at);
  const time = Buffer.concat([varint(8), varint(seconds), varint(16), varint(Math.floor((at - seconds) * 1e9))]);
  return Buffer.concat([field(1, time), field(2, jpeg), field(3, Buffer.from("jpeg")), field(4, Buffer.from(frameId))]);
}

// What a message is about. A new window needs only the newest message of each.
function about(topic, message) {
  const thing = message.subject ?? message.track ?? message.name ?? message.observation_id;
  const { property, relation } = message.belief ?? message;
  return [topic, thing, property || relation || message.kind].join(" ");
}

/** refusal(request): null, or the status line that a connection gets, such as "403 Forbidden". */
export function createDoor2({ server, path = "/ws/door2", refusal = () => null, timers = globalThis }) {
  const channels = new Map(); // id -> { id, topic, encoding, schemaName, schema, picture? }
  const clients = new Set(); // { socket, subscriptions: Map(subscription id -> channel) }
  const newest = new Map(); // about() -> { topic, payload, at }
  let cameraTimer = null;

  const forClient = ({ id, topic, encoding, schemaName, schema }) => ({ id, topic, encoding, schemaName, schema });
  const say = (client, message) => client.socket.write(frame(TEXT, Buffer.from(JSON.stringify(message))));

  function offer(channel) {
    const id = channels.size + 1;
    channels.set(id, { id, ...channel });
    for (const client of clients) say(client, { op: "advertise", channels: [forClient(channels.get(id))] });
  }

  function deliver(client, subscription, payload, at) {
    const head = Buffer.alloc(13);
    head[0] = 1; // message data
    head.writeUInt32LE(subscription, 1);
    head.writeBigUInt64LE(BigInt(Math.round(at * 1e6)) * 1000n, 5);
    client.socket.write(frame(BINARY, Buffer.concat([head, payload])));
  }

  function publish(topic, payload, at) {
    for (const client of clients) {
      for (const [subscription, channel] of client.subscriptions) if (channel.topic === topic) deliver(client, subscription, payload, at);
    }
  }

  function sendPictures() {
    const wanted = new Set([...clients].flatMap((c) => [...c.subscriptions.values()]).filter((channel) => channel.picture));
    for (const { topic, picture } of wanted) {
      const at = picture.now();
      publish(topic, compressedImage(picture.jpeg, at, topic), at);
    }
    cameraTimer = wanted.size ? timers.setTimeout(sendPictures, PICTURE_MS) : null;
  }

  function subscribe(client, { id, channelId }) {
    const channel = channels.get(channelId);
    if (!channel) return;
    client.subscriptions.set(id, channel);
    for (const known of newest.values()) if (known.topic === channel.topic) deliver(client, id, known.payload, known.at);
    if (channel.picture && cameraTimer === null) sendPictures();
  }

  function hear(client, { kind, payload }) {
    if (kind === CLOSE) return void client.socket.end(frame(CLOSE, payload.subarray(0, 2)));
    if (kind === PING) return void client.socket.write(frame(PONG, payload));
    if (kind !== TEXT) return undefined;
    const message = JSON.parse(payload.toString("utf8"));
    if (message.op === "subscribe") message.subscriptions.forEach((s) => subscribe(client, s));
    if (message.op === "unsubscribe") message.subscriptionIds.forEach((id) => client.subscriptions.delete(id));
    return undefined;
  }

  function onUpgrade(request, socket) {
    const asked = (request.headers["sec-websocket-protocol"] ?? "").split(",").map((word) => word.trim());
    const protocol = PROTOCOLS.find((word) => asked.includes(word));
    const key = request.headers["sec-websocket-key"];
    socket.on("error", () => socket.destroy());
    let no = protocol && key ? refusal(request) : "400 Bad Request";
    if (new URL(request.url, "http://x").pathname !== path) no = "404 Not Found";
    if (no) return void socket.end(`HTTP/1.1 ${no}\r\n\r\n`);
    const accept = createHash("sha1").update(key + ACCEPT).digest("base64");
    const lines = ["HTTP/1.1 101 Switching Protocols", "Upgrade: websocket", "Connection: Upgrade", `Sec-WebSocket-Accept: ${accept}`];
    socket.write([...lines, `Sec-WebSocket-Protocol: ${protocol}`, "", ""].join("\r\n"));
    const client = { socket, subscriptions: new Map() };
    clients.add(client);
    socket.on("close", () => clients.delete(client));
    let bytes = Buffer.alloc(0);
    socket.on("data", (part) => {
      bytes = Buffer.concat([bytes, part]);
      const read = bytes.length > 2 * MAX_BYTES ? null : readFrames(bytes);
      if (!read) return void socket.destroy();
      bytes = read.rest;
      try {
        read.frames.forEach((one) => hear(client, one));
      } catch {
        socket.destroy(); // not a message of this protocol
      }
      return undefined;
    });
    say(client, { op: "serverInfo", name: "Hive play server", capabilities: [], supportedEncodings: [] });
    return say(client, { op: "advertise", channels: [...channels.values()].map(forClient) });
  }

  server.on("upgrade", onUpgrade);
  for (const topic of WORLD) offer({ topic, encoding: "json", schemaName: topic.split("/").at(-1), schema: "" });

  return {
    send(topic, message, at) {
      if (!WORLD.includes(topic)) return;
      const payload = Buffer.from(JSON.stringify(message));
      const key = about(topic, message);
      newest.delete(key); // so that the order of the map is the order of the messages
      newest.set(key, { topic, payload, at });
      publish(topic, payload, at);
    },
    addCamera(topic, jpeg, now) {
      offer({ topic, encoding: "protobuf", schemaName: "foxglove.CompressedImage", schema: "", picture: { jpeg, now } });
    },
    /** Closes every connection. The server itself goes on and takes new ones. */
    dropAll: () => clients.forEach((client) => client.socket.destroy()),
    close() {
      timers.clearTimeout(cameraTimer);
      cameraTimer = null;
      server.off("upgrade", onUpgrade);
      clients.forEach((client) => client.socket.destroy());
    },
  };
}
