// The Models page: which AI model does which job. No key ever passes here, only whether one is present.
import { request } from "./request.js";
import { requireName } from "./session.js";

const BASE = "/api/exec/llm/slots";

// Saving and testing send the fixed test steps to the model first, which can take minutes.
const TEST_MS = 10 * 60 * 1000;

const address = (job, robotId, action = "") =>
  `${BASE}/${encodeURIComponent(job)}${action}${robotId ? `?robot_id=${encodeURIComponent(robotId)}` : ""}`;

export const listSlots = ({ signal } = {}) => request("GET", BASE, { signal });

export async function saveSlot(slot) {
  const chosen_by = await requireName();
  // These two fields stand only in answers.
  const { last_check: _check, key_present: _key, ...choice } = slot;
  const body = { ...choice, schema: "hive.model_slot/v1", chosen_by };
  return request("PUT", address(slot.job), { body, timeoutMs: TEST_MS });
}

export const testSlot = (job, robotId) => request("POST", address(job, robotId, "/test"), { timeoutMs: TEST_MS });

export const clearSlot = (job, robotId) => request("DELETE", address(job, robotId), { as: "none" });
