// The model settings of the play server: which AI model does which job. It calls no model and knows no key.
import { readJson } from "./script.mjs";

const SAMPLES = ["decide", "drone-thinks-less", "google-with-consent"];
const ROUTE = /^\/api\/exec\/llm\/slots\/([a-z_]+)(\/test)?$/;
const FAILS = "fails";
const CAMPUS = "https://llm-api.arc.vt.edu/api/v1";
/* What the Executive can show that a working key does not: the words are the ones of hive_common and hive_exec. */
const WORDS = {
  "vpn-off": `The VT Campus VPN is off: ${CAMPUS} refused the call. HTTP 403: API access is restricted to the VT Campus VPN.`,
  "wrong-key": `The key for ${CAMPUS} is wrong or switched off. HTTP 401: Your session has expired or the token is invalid.`,
  "no-key": `The desktop has no key for ${CAMPUS}, so nothing is sent there.`,
  "planner-fails": "Test step 2 of 3: a wrong answer",
};
export const MODEL_FAULTS = Object.keys(WORDS);

const refuse = (refusal, words) => ({ status: 409, body: { schema: "hive.exec_refusal/v1", refusal, words } });

/** missionState(): the word of the mission state, or undefined without a mission. fault: one of MODEL_FAULTS, or none. */
export function createModels({ now, missionState = () => undefined, fault }) {
  let slots = SAMPLES.map((name) => readJson(`executive/examples/model_slot--${name}.json`));
  if (fault) slots = [...slots, { ...slots[0], job: "planner", model_id: "DeepSeek-V4.1-Flash", thinking: undefined }];
  const hit = (slot) => Boolean(fault) && (fault === "planner-fails" ? slot.job === "planner" : slot.endpoint === CAMPUS);

  const same = (job, robotId) => (slot) => slot.job === job && slot.robot_id === robotId;
  const passed = ({ job, model_id }) => ({ job, model_id, at: now(), passed: true, took_s: 0, version_seen: "play server, no model was called" });
  const failed = ({ job, model_id }) => ({ job, model_id, at: now(), passed: false, took_s: 0, words: "The service does not list this name." });
  const check = (slot) => {
    if (hit(slot)) return { ...slot, key_present: fault !== "no-key", last_check: { ...failed(slot), words: WORDS[fault] } };
    return { ...slot, last_check: slot.model_id === FAILS ? failed(slot) : passed(slot) };
  };
  const locked = () => ![undefined, "ended", "suspended"].includes(missionState());
  if (fault) slots = slots.map((slot) => (hit(slot) ? check(slot) : slot));

  function put(slot) {
    const old = slots.find(same(slot.job, slot.robot_id));
    slots = old ? slots.map((s) => (s === old ? slot : s)) : [...slots, slot];
    return { status: 200, body: slot };
  }

  function save(job, body) {
    if (body.job !== job) return refuse("wrong_state", `The address says ${job}, the setting says ${body.job}.`);
    if (hit(body)) return refuse(fault === "no-key" ? "model_not_allowed" : "check_failed", WORDS[fault]);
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
