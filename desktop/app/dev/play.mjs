// The play server: answers every address the app uses and plays the shared mission. Run: npm run play -- --help
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { ONBOARDING, createComposer } from "./composer.mjs";
import { createDoor2 } from "./door2.mjs";
import { createFleetState } from "./fleetState.mjs";
import { createGateways } from "./gateways.mjs";
import { createMissionState } from "./missionState.mjs";
import { MODEL_FAULTS, createModels } from "./models.mjs";
import { checkPage, schemas } from "./pages.mjs";
import { createPerson, createPlayer } from "./player.mjs";
import { GRAY_JPEG, createNames, httpOf, listCases, loadScript, pageAt, readJson, readMission, readPackages, robotsBeforeResume } from "./script.mjs";

const DIST = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../dist");
const VITE = ["http://localhost:5173", "http://127.0.0.1:5173"];
const COMMENT_MS = 5000;
const FLEET_MS = 1000;
const NOT_BUILT = 'The app is not built yet: run "npm run dev" in a second window and open http://localhost:5173.';
const TYPES = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml",
  ".png": "image/png", ".ico": "image/x-icon", ".woff2": "font/woff2", ".map": "application/json", ".txt": "text/plain; charset=utf-8",
};

function serviceOf(address) {
  const [, first, second] = /^\/api\/(\w+)(?:\/([^/]+))?/.exec(address) ?? [];
  return first === "gw" ? second : first;
}

function checked(answer) {
  for (const body of [answer.body].flat()) if (body?.schema && schemas.has(body.schema)) checkPage(body);
  return answer;
}

function staticFile(dist, address) {
  const file = path.join(dist, address === "/" ? "index.html" : decodeURIComponent(address));
  const inside = file.startsWith(dist + path.sep) && fs.existsSync(file) && fs.statSync(file).isFile();
  if (inside) return { status: 200, type: TYPES[path.extname(file)] ?? "application/octet-stream", raw: fs.readFileSync(file) };
  return { status: 404, type: TYPES[".txt"], raw: fs.existsSync(dist) ? "There is no such page." : NOT_BUILT };
}

/** origins: more pages that may use the server, next to its own page and the one of "npm run dev". dist: the folder of the built app. */
export async function createPlay(options = {}) {
  const { caseId = null, speed = 10, at = 0, port = 0, onboarding = ONBOARDING[0], modelsFault, quiet = true, origins = [], dist = DIST } = options;
  const say = quiet ? () => {} : (words) => console.log(words);
  const { lines, epoch, ends } = loadScript({ caseId });
  const names = createNames();
  const packages = readPackages();
  const requests = [];
  const down = new Set();
  const refusals = []; // { path, body, status } of refuseNext
  const logStreams = new Set();
  const fleetStreams = new Set();
  let url = "";
  let fleetSoon = null;

  // ---- the person of the script

  function waitingFor() {
    const line = player.waiting();
    if (!line) return null;
    const { method, path: address } = httpOf(line.carrier);
    const body = structuredClone(names.put(line.body));
    // Stops and re-arms outside the script raise the latch number.
    if (body.latch_epoch !== undefined) body.latch_epoch = fleet.get(address.split("/")[3]).values.latch_epoch;
    return { n: line.n, from: line.from, method, path: address, body };
  }

  async function send({ method, path: address, body }) {
    const response = await fetch(url + address, { method, headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
    if (!response.ok) throw new Error(`${method} ${address}: ${response.status} ${await response.text()}`);
  }

  const script = createPerson({ waitingFor, send, state: () => mission.state() });

  // ---- the services

  const player = createPlayer({
    lines, epoch, speed, at,
    onLine(line, { body, byScript } = {}) {
      if (line.person && !byScript) names.learn(line.body, body);
      const played = { ...line, body: body ?? names.put(line.body) };
      fleet.apply(played);
      mission.apply(played);
      if (/^\/hive\/world\/(observe|observations|changes)$/.test(line.carrier ?? "")) {
        door2.send(line.carrier.replace(/observe$/, "observations"), played.body, player.now());
      }
      script.look();
    },
    onWait(line) {
      say(`${Math.round(line.t)} s: the mission waits for you: ${line.note ?? line.carrier}`);
      script.look();
    },
    onEnd: () => say(`The lines are used up. ${ends}`),
  });

  function fleetChanged() {
    composer.look();
    fleetSoon ??= setImmediate(() => {
      fleetSoon = null;
      sendFleet();
    });
  }

  const fleet = createFleetState({ sample: readMission()[9].body, now: player.now, onChange: fleetChanged });
  const mission = createMissionState({
    now: player.now,
    script: player,
    notReady: () => gateways.notReady(robotsBeforeResume(mission.state().plan, mission.state().tasks).filter((id) => packages[id])),
    onEvent: (row) => logStreams.forEach((stream) => stream.write(rowText(row))),
  });
  const composer = createComposer({ now: player.now, packages, onboarding, isLatched: fleet.latched, speed });
  const gateways = createGateways({
    fleet, mission, speed, script: player, calibration: composer,
    params: readJson("gateway/examples/flight_settings--read.json"),
    buttons: (id) => packages[id].remote_control.controls.map((control) => control.id),
  });
  const models = createModels({ now: player.now, missionState: () => mission.state().state, fault: modelsFault });

  // ---- streams

  const rowText = (row) => `id: ${row.seq}\nevent: log\ndata: ${JSON.stringify(row)}\n\n`;
  const fleetText = () => `event: fleet\ndata: ${JSON.stringify(checked({ body: fleet.status() }).body)}\n\n`;
  const sendFleet = () => fleetStreams.size && fleetStreams.forEach((stream) => stream.write(fleetText()));

  function openStream(response, streams, first) {
    response.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store", connection: "keep-alive" });
    response.write(`: hello\n\n${first}`);
    streams?.add(response);
    const comment = setInterval(() => response.write(": still here\n\n"), COMMENT_MS);
    response.on("close", () => {
      clearInterval(comment);
      streams?.delete(response);
    });
  }

  function stream(address, query, response) {
    if (address === "/api/fleet/events") openStream(response, fleetStreams, fleetText());
    else if (address === "/api/composer/events") openStream(response, null, "");
    else if (address === "/api/exec/events") {
      const after = Number(query.get("after") ?? 0);
      openStream(response, logStreams, mission.log().filter((row) => row.seq > after).map(rowText).join(""));
    } else return false;
    return true;
  }

  // ---- answers

  function files(address) {
    if (address === "/api/exec/health") return { status: 200 };
    if (/^\/api\/exec\/missions\/[^/]+\/export$/.test(address)) {
      return { status: 200, type: "application/x-ndjson", raw: mission.log().map((row) => `${JSON.stringify(row)}\n`).join("") };
    }
    const [, frame] = /^\/api\/exec\/missions\/[^/]+\/frames\/([^/]+)$/.exec(address) ?? [];
    if (frame && mission.hasPicture(frame)) return { status: 200, type: "image/jpeg", raw: GRAY_JPEG };
    if (address.startsWith("/api/") || address.startsWith("/lichtblick")) return { status: 404, body: { detail: "There is no such address." } };
    return staticFile(dist, address);
  }

  function answer({ method, path: address, query, bytes }) {
    const page = pageAt(`${method} ${address}`);
    let body;
    if (page) {
      try {
        body = checkPage(JSON.parse(bytes.toString("utf8")), page);
      } catch (error) {
        say(`${method} ${address}: ${error.message}`);
        return { status: 422, body: { detail: error.message } };
      }
    }
    const request = { method, path: address, query, body, bytes };
    for (const service of [mission, models, fleet, gateways, composer]) {
      const given = service.handle(request);
      if (given) return given;
    }
    return method === "GET" ? files(address) : { status: 404, body: { detail: "There is no such address." } };
  }

  const ownOrigin = (origin) => !origin || [url, url.replace("127.0.0.1", "localhost"), ...VITE, ...origins].includes(origin);

  async function serve(request, response) {
    const { method } = request;
    const { pathname, searchParams: query } = new URL(request.url, "http://127.0.0.1");
    const bytes = Buffer.concat(await request.toArray());
    if (["POST", "PUT", "DELETE"].includes(method)) {
      const isFile = pathname.startsWith("/api/composer/files/");
      let body;
      try {
        body = isFile || !bytes.length ? undefined : JSON.parse(bytes.toString("utf8"));
      } catch {
        body = undefined; // answer() says what is wrong with it
      }
      requests.push({ method, path: pathname + (query.size ? `?${query}` : ""), body });
    }
    const planned = refusals.findIndex((r) => r.path === pathname);
    let given;
    if (!ownOrigin(request.headers.origin)) given = { status: 403, body: { detail: "Another page may not use this server." } };
    else if (down.has(serviceOf(pathname))) given = { status: 502 };
    else if (planned !== -1) given = refusals.splice(planned, 1)[0];
    else if (method === "GET" && stream(pathname, query, response)) return;
    else given = checked(answer({ method, path: pathname, query, bytes }));
    const headers = { "cache-control": "no-store", ...(given.type ? { "content-type": given.type } : given.body && { "content-type": "application/json" }) };
    response.writeHead(given.status, headers);
    response.end(given.raw ?? (given.body && JSON.stringify(given.body)));
  }

  const server = http.createServer((request, response) => {
    serve(request, response).catch((error) => {
      console.error(`${request.method} ${request.url}: ${error.message}`);
      if (!response.headersSent) response.writeHead(error instanceof URIError ? 404 : 500, { "content-type": "application/json" });
      response.end(JSON.stringify({ detail: error.message }));
    });
  });
  const door2 = createDoor2({
    server,
    refusal: ({ headers }) => (down.has("door2") ? "502 Bad Gateway" : ownOrigin(headers.origin) ? null : "403 Forbidden"),
  });
  for (const pkg of Object.values(packages)) {
    for (const { topic, compression, kind } of pkg.streams) {
      if (topic && compression === "jpeg" && kind.endsWith("camera")) door2.addCamera(topic, GRAY_JPEG, player.now);
    }
  }

  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", resolve);
  });
  url = `http://127.0.0.1:${server.address().port}`;
  const ticks = setInterval(sendFleet, FLEET_MS);
  player.start();

  return {
    url, waitingFor, requests,
    person: script.person,
    runTo: script.runTo,
    state: () => mission.state(),
    fleet: () => fleet.status(),
    setDown(service, isDown) {
      if (!isDown) return void down.delete(service);
      down.add(service);
      if (service === "exec") logStreams.forEach((response) => response.destroy());
      if (service === "fleet") fleetStreams.forEach((response) => response.destroy());
      if (service === "door2") door2.dropAll();
      return undefined;
    },
    refuseNext: (address, body, status = 409) => void refusals.push({ path: address, body, status }),
    async close() {
      clearInterval(ticks);
      clearImmediate(fleetSoon);
      for (const part of [player, gateways, composer, door2]) part.close();
      server.closeAllConnections();
      await new Promise((resolve) => server.close(resolve));
    },
  };
}

// ---- the command line

const HELP = `npm run play -- [--case <id>] [--speed <mission seconds per second, 10>] [--at <second>] [--port 8780]
                [--onboarding ${ONBOARDING.join("|")}]
                [--models ${MODEL_FAULTS.join("|")}]
The cases:
${listCases().map(({ id, title }) => `  ${id.padEnd(20)}${title}`).join("\n")}`;

function stopWith(words) {
  console.error(words);
  process.exit(1);
}

function readOptions() {
  const text = { type: "string" };
  const options = { case: text, speed: text, at: text, port: text, onboarding: text, models: text, help: { type: "boolean" } };
  try {
    return parseArgs({ options }).values;
  } catch (error) {
    return stopWith(`${error.message}\n${HELP}`);
  }
}

async function main() {
  const { case: caseId, speed = "10", at = "0", port = "8780", onboarding = ONBOARDING[0], models: modelsFault, help } = readOptions();
  if (help) return console.log(HELP);
  if (caseId !== undefined && !listCases().some(({ id }) => id === caseId)) stopWith(`There is no case "${caseId}".\n${HELP}`);
  if (![speed, at, port].every((n) => /^\d+(\.\d+)?$/.test(n)) || !ONBOARDING.includes(onboarding)) stopWith(HELP);
  if (modelsFault !== undefined && !MODEL_FAULTS.includes(modelsFault)) stopWith(HELP);
  try {
    const play = await createPlay({ caseId, speed: Number(speed), at: Number(at), port: Number(port), onboarding, modelsFault, quiet: false });
    console.log(`The play server runs on ${play.url}. It plays: ${loadScript({ caseId }).title}. Stop it with Ctrl+C.`);
    console.log("Nothing it shows is evidence that a robot works. It has no robot, no AI model and no camera.");
    console.log("It plays the goal, the plan and the pictures of the shared mission, whatever you type.");
    console.log("In the shared files no button has passed its test yet. Here all buttons count as passed.");
    return console.log(fs.existsSync(DIST) ? `Open ${play.url} in Chrome or Edge.` : NOT_BUILT);
  } catch (error) {
    return stopWith(error.code === "EADDRINUSE" ? `Port ${port} is taken. Stop the other program, or choose a port with --port.` : error.message);
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await main();
