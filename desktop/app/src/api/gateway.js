// What the app sends straight to the gateway of one robot: stop, re-arm, held button, hand back, flight settings.
import { makeId } from "./ids.js";
import { request } from "./request.js";
import { requireName } from "./session.js";

/** The same three as in the front door's Caddyfile. A stop goes to all of them, whatever the fleet service says. */
export const GATEWAYS = ["rover-01", "mule-01", "drone-01"];

const address = (robotId, action) => `/api/gw/${encodeURIComponent(robotId)}/${action}`;

/** Asks for no name: a stop never waits for a dialog. */
export const postStop = (robotId, body, { signal } = {}) =>
  request("POST", address(robotId, "stop"), { body, signal, timeoutMs: 6000, keepalive: true });

export async function rearm(robotId, { latchEpoch, looked }) {
  const by = await requireName();
  return request("POST", address(robotId, "rearm"), {
    body: {
      schema: "hive.rearm_request/v1",
      rearm_id: makeId("rearm"),
      by,
      latch_epoch: latchEpoch,
      looked_at_robot: Boolean(looked),
    },
  });
}

/** The release is sent with keepalive, so that it still leaves when the page closes in the same moment. */
export const postHold = (robotId, body, { signal } = {}) =>
  request("POST", address(robotId, "manual"), { body, signal, timeoutMs: 1000, keepalive: body.pressed === false });

/** For a page that closes now: the browser sends the beacon after the page is gone. */
export function beaconHold(robotId, body) {
  const blob = new Blob([JSON.stringify(body)], { type: "application/json" });
  return navigator.sendBeacon(address(robotId, "manual"), blob);
}

export async function handBack(robotId) {
  const by = await requireName();
  return request("PUT", address(robotId, "mode"), { body: { schema: "hive.mode_request/v1", mode: "agent", by } });
}

export const flightSettings = ({ signal } = {}) => request("GET", address("drone-01", "params"), { signal });
