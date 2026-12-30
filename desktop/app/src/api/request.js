// One way to call the services: plain fetch, a time limit, and every failure turned into a RequestError with words.

export const SERVICES = {
  exec: { name: "The Executive", still: "STOP ALL and the Fleet tab still work. The mission cannot be changed." },
  fleet: { name: "The fleet service", still: "STOP ALL and the mission still work. The robot values on screen are old." },
  composer: { name: "The Composer", still: "Missions and STOP ALL still work. Robots cannot be added or tested." },
  "rover-01": { name: "The gateway of rover-01", still: "The other robots still answer. Use the physical stop for this one." },
  "mule-01": { name: "The gateway of mule-01", still: "The other robots still answer. Use the physical stop for this one." },
  "drone-01": { name: "The gateway of drone-01", still: "The other robots still answer. The safety pilot takes the drone." },
  door2: { name: "The live map feed", still: "The mission and STOP ALL still work. The map is old." },
};

export function serviceOf(path) {
  const clean = String(path).split("?")[0];
  if (clean.startsWith("/api/exec")) return "exec";
  if (clean.startsWith("/api/composer")) return "composer";
  if (clean.startsWith("/ws/door2")) return "door2";
  const gateway = /^\/api\/gw\/([^/]+)/.exec(clean);
  if (gateway) {
    const robot = decodeURIComponent(gateway[1]);
    if (Object.hasOwn(SERVICES, robot)) return robot;
  }
  return "fleet";
}

export class RequestError extends Error {
  constructor({ kind, status = null, service, code = null, words, body = null }) {
    super(words);
    this.name = "RequestError";
    this.kind = kind;
    this.status = status;
    this.service = service;
    this.code = code;
    this.words = words;
    this.body = body;
  }
}

const DOWN_STATUS = new Set([502, 503, 504]);

function refusalOf(body) {
  if (!body || typeof body !== "object") return null;
  if (body.schema === "hive.exec_refusal/v1") return { code: body.refusal, words: body.words };
  if (body.schema === "hive.composer_refusal/v1") return { code: body.code, words: body.says };
  if (body.schema === "hive.gateway_answer/v1" && body.accepted === false) {
    const refused = Array.isArray(body.refused) ? body.refused : [];
    return { code: refused[0]?.code ?? null, words: refused.map((r) => r.text).join(" ") || null };
  }
  return null;
}

function parse(text) {
  if (!text) return undefined;
  try {
    return JSON.parse(text);
  } catch {
    return undefined;
  }
}

export async function request(method, path, { body, as = "json", timeoutMs = 10000, signal, keepalive } = {}) {
  const service = serviceOf(path);
  const name = SERVICES[service].name;
  const fail = (fields) => new RequestError({ service, ...fields });

  const timer = new AbortController();
  const stopTimer = setTimeout(() => timer.abort(), timeoutMs);
  const onCallerAbort = () => timer.abort();
  signal?.addEventListener("abort", onCallerAbort);

  const init = { method, signal: timer.signal, headers: {} };
  if (keepalive) init.keepalive = true;
  if (body !== undefined && body !== null) {
    if (typeof Blob !== "undefined" && body instanceof Blob) {
      init.body = body;
    } else {
      init.body = JSON.stringify(body);
      init.headers["content-type"] = "application/json";
    }
  }

  let response;
  let text;
  try {
    if (signal?.aborted) throw new DOMException("aborted", "AbortError");
    response = await fetch(path, init);
    text = await response.text();
  } catch {
    if (signal?.aborted) throw fail({ kind: "aborted", words: "The request was cancelled." });
    throw fail({ kind: "down", words: `${name} does not answer.` });
  } finally {
    clearTimeout(stopTimer);
    signal?.removeEventListener("abort", onCallerAbort);
  }

  const status = response.status;
  if (DOWN_STATUS.has(status)) throw fail({ kind: "down", status, words: `${name} does not answer.` });

  const parsed = parse(text);
  const refusal = refusalOf(parsed);
  if (refusal) {
    throw fail({
      kind: "refused",
      status,
      code: refusal.code,
      words: refusal.words || `${name} refused the request.`,
      body: parsed,
    });
  }
  if (!response.ok) {
    throw fail({ kind: "failed", status, words: `${name} refused the request (HTTP ${status}).`, body: parsed ?? null });
  }
  if (as === "none") return undefined;
  if (as === "text") return text;
  if (status === 204) return null;
  if (parsed === undefined) throw fail({ kind: "failed", status, words: `${name} sent an answer the app cannot read.` });
  return parsed;
}
