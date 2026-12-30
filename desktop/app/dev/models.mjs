// The model settings of the play server: which AI model does which job. It calls no model and knows no key.
import { readJson } from "./script.mjs";

const SAMPLES = ["decide", "drone-thinks-less", "google-with-consent"];
const ROUTE = /^\/api\/exec\/llm\/slots\/([a-z_]+)(\/test)?$/;
const FAILS = "fails";

const refuse = (refusal, words) => ({ status: 409, body: { schema: "hive.exec_refusal/v1", refusal, words } });

/** missionState(): the word of the mission state, or undefined without a mission. */
export function createModels({ now, missionState = () => undefined }) {
  let slots = SAMPLES.map((name) => readJson(`executive/examples/model_slot--${name}.json`));

  const same = (job, robotId) => (slot) => slot.job === job && slot.robot_id === robotId;
  const passed = ({ job, model_id }) => ({ job, model_id, at: now(), passed: true, took_s: 0, version_seen: "play server, no model was called" });
  const failed = ({ job, model_id }) => ({ job, model_id, at: now(), passed: false, took_s: 0, words: "The service does not list this name." });
  const check = (slot) => ({ ...slot, last_check: slot.model_id === FAILS ? failed(slot) : passed(slot) });
  const locked = () => ![undefined, "ended", "suspended"].includes(missionState());

  function put(slot) {
    const old = slots.find(same(slot.job, slot.robot_id));
    slots = old ? slots.map((s) => (s === old ? slot : s)) : [...slots, slot];
    return { status: 200, body: slot };
  }

  function save(job, body) {
    if (body.job !== job) return refuse("wrong_state", `The address says ${job}, the setting says ${body.job}.`);
    if (body.model_id === FAILS) return refuse("check_failed", `${failed(body).words} The setting before stays.`);
    const known = slots.find((slot) => slot.endpoint === body.endpoint && slot.key_present !== undefined);
    return put(check({ ...body, key_present: known?.key_present ?? false }));
  }

  return {
    handle({ method, path, query, body }) {
      if (path === "/api/exec/llm/slots" && method === "GET") return { status: 200, body: slots };
      const [found, job, test] = ROUTE.exec(path) ?? [];
      if (!found) return null;
      const slot = slots.find(same(job, query?.get("robot_id") ?? undefined));
      if (test) {
        if (method !== "POST") return null;
        return slot ? put(check(slot)) : refuse("wrong_state", "No model is chosen for this job.");
      }
      if (method !== "PUT" && method !== "DELETE") return null;
      if (locked()) return refuse("wrong_state", "A mission runs. Models change only between missions or while it is suspended.");
      if (method === "PUT") return save(job, body);
      slots = slots.filter((s) => s !== slot);
      return { status: 204 };
    },
  };
}
