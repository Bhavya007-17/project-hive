// The shared worker: all windows of the app hang on one hub, so the browser holds two event streams and not two per window.
import { createHub } from "./hub.js";
import { margin } from "./words.js";

const hub = createHub({
  fetch: (...args) => globalThis.fetch(...args),
  EventSource: globalThis.EventSource,
  setTimeout: (...args) => globalThis.setTimeout(...args),
  clearTimeout: (id) => globalThis.clearTimeout(id),
  reconnectMs: margin("M-reconnect").start * 1000,
});

globalThis.onconnect = (event) => hub.connect(event.ports[0]);
