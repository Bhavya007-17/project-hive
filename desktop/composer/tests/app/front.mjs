// The one address of the app for a run by hand against the real Composer service: http://127.0.0.1:8780.
// /api/composer goes to the service on 8789, everything else (the built app, the other services) to the play server.
// Build the app first (npm run build in desktop/app), start serve.py, then: node desktop/composer/tests/app/front.mjs
import http from "node:http";
import { createPlay } from "../../../app/dev/play.mjs";

const FRONT = 8780;
const COMPOSER = 8789;
const play = await createPlay({ origins: [`http://127.0.0.1:${FRONT}`, `http://localhost:${FRONT}`] });
const playPort = Number(new URL(play.url).port);

http
  .createServer((request, response) => {
    const port = request.url.startsWith("/api/composer/") ? COMPOSER : playPort;
    // like the Caddyfile of the Hive desktop: the Host of the target, the Origin of the browser
    const headers = { ...request.headers, host: `127.0.0.1:${port}` };
    const sent = http.request({ host: "127.0.0.1", port, path: request.url, method: request.method, headers }, (answer) => {
      response.writeHead(answer.statusCode, answer.headers);
      answer.pipe(response);
    });
    sent.on("error", () => response.writeHead(502).end("That service does not answer."));
    response.on("close", () => sent.destroy());
    request.pipe(sent);
  })
  .listen(FRONT, "127.0.0.1", () => console.log(`The app is at http://127.0.0.1:${FRONT}`));
