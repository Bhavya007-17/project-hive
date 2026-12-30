// Starts the whole app in a test page against a real play server: the hub runs in the page instead of in a shared worker.
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { vi } from "vitest";
import App from "../../src/App.jsx";
import { startClient } from "../../src/api/client.js";
import { createHub } from "../../src/api/hub.js";
import { setName } from "../../src/api/session.js";
import { closeStopRun } from "../../src/stop/useStop.js";
import { createPlay } from "../play.mjs";
import { createEventSource } from "./eventSource.mjs";

const RECONNECT_MS = 50;

// Two ends of one wire. Messages are copied, as between a window and its worker.
function portPair() {
  const ends = [{}, {}];
  ends.forEach((end, i) => {
    const other = ends[1 - i];
    end.postMessage = (message) => {
      const data = structuredClone(message);
      queueMicrotask(() => other.onmessage?.({ data }));
    };
    end.close = () => {
      end.onmessage = null;
      other.onmessage = null;
    };
  });
  return ends;
}

function bytesOf(blob) {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(new Uint8Array(reader.result));
    reader.readAsArrayBuffer(blob);
  });
}

// jsdom has its own AbortSignal and its own Blob, and Node's fetch takes neither.
function createFetch(home, realFetch) {
  return async (address, { signal, body, ...init } = {}) => {
    const stopped = new Promise((_, reject) => {
      const stop = () => reject(new DOMException("aborted", "AbortError"));
      if (signal?.aborted) stop();
      signal?.addEventListener("abort", stop);
    });
    stopped.catch(() => {});
    const bytes = body instanceof Blob ? await bytesOf(body) : body;
    const type = body?.type ? { "content-type": body.type } : {};
    const sent = realFetch(new URL(address, home), { ...init, headers: { ...type, ...init.headers }, ...(bytes !== undefined && { body: bytes }) });
    return Promise.race([sent, stopped]);
  };
}

function createWebSocket(home, RealWebSocket) {
  const inAct = (fn) => fn && ((event) => act(() => void fn(event)));
  return class extends RealWebSocket {
    constructor(address, protocols) {
      super(new URL(new URL(address).pathname, home.replace("http", "ws")).href, protocols);
    }

    set onopen(fn) {
      super.onopen = inAct(fn);
    }

    set onmessage(fn) {
      super.onmessage = inAct(fn);
    }

    set onclose(fn) {
      super.onclose = inAct(fn);
    }
  };
}

function createNotification() {
  return class Notification {
    static permission = "granted";
    static count = 0;
    static requestPermission = async () => "granted";

    constructor(title, options) {
      Object.assign(this, { title, ...options });
      this.constructor.count += 1;
    }

    close() {}
  };
}

async function go(hash) {
  if (window.location.hash === hash) return;
  await act(async () => {
    const arrived = new Promise((resolve) => window.addEventListener("hashchange", resolve, { once: true }));
    window.location.hash = hash;
    await arrived;
  });
}

const POINTER = { pointerId: 1, pointerType: "mouse", isPrimary: true, button: 0 };

const user = {
  click: (element) => fireEvent.click(element),
  type: (element, text) => fireEvent.change(element, { target: { value: text } }),
  hold: (element) => fireEvent.pointerDown(element, { ...POINTER, buttons: 1 }),
  release: (element) => fireEvent.pointerUp(element, { ...POINTER, buttons: 0 }),
};

/** close() puts everything back. Call it in afterEach. */
export async function startApp({ caseId, speed = 0, at = 0, onboarding, name = "Sam", hash = "#/mission" } = {}) {
  const play = await createPlay({ caseId, speed, at, onboarding, origins: [window.location.origin] });
  const fetch = createFetch(play.url, globalThis.fetch);
  vi.stubGlobal("fetch", fetch);
  vi.stubGlobal("EventSource", createEventSource(fetch));
  vi.stubGlobal("WebSocket", createWebSocket(play.url, globalThis.WebSocket));
  vi.stubGlobal("Notification", createNotification());
  // jsdom draws nothing, and would print an error for each frame of a map.
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  // jsdom has no addresses for pictures either.
  const { createObjectURL, revokeObjectURL } = URL;
  let pictures = 0;
  Object.assign(URL, { createObjectURL: () => `blob:picture-${(pictures += 1)}`, revokeObjectURL: () => {} });
  const realBeacon = navigator.sendBeacon;
  navigator.sendBeacon = (address, body) => {
    fetch(address, { method: "POST", body }).catch(() => {});
    return true;
  };
  await go(hash);
  if (name) setName(name);

  const hub = createHub({
    fetch,
    EventSource: globalThis.EventSource,
    setTimeout: (...args) => setTimeout(...args),
    clearTimeout: (id) => clearTimeout(id),
    reconnectMs: RECONNECT_MS,
  });
  const [windowEnd, hubEnd] = portPair();
  hub.connect(hubEnd);
  const client = startClient(windowEnd);
  const take = windowEnd.onmessage;
  windowEnd.onmessage = (event) => act(() => void take(event));
  render(<App />);

  return {
    play,
    screen,
    user,
    go,
    async close() {
      cleanup();
      // A stop that no gateway answered goes on without a screen, and would go on into the next test.
      closeStopRun();
      client.close();
      hub.close();
      await play.close();
      vi.unstubAllGlobals();
      vi.mocked(HTMLCanvasElement.prototype.getContext).mockRestore();
      Object.assign(URL, { createObjectURL, revokeObjectURL });
      navigator.sendBeacon = realBeacon;
    },
  };
}
