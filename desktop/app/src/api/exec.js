// The buttons of the mission: builds each message for the Executive, posts it and shares the answer with every window.
import { getClient } from "./client.js";
import { makeId } from "./ids.js";
import { request } from "./request.js";
import { requireName } from "./session.js";

const BASE = "/api/exec";
const MISSION = `${BASE}/mission`;
const part = encodeURIComponent;

/** Every route here answers with the mission state. It goes to the other windows before the caller goes on. */
async function post(path, body) {
  const answer = await request("POST", path, { body });
  if (answer?.schema === "hive.mission_state/v1") getClient().publishMission(answer);
  return answer;
}

async function act(path, words) {
  const operator_name = await requireName();
  const body = { schema: "hive.operator_act/v1", act_id: makeId("act"), operator_name };
  if (words) body.words = words;
  return post(path, body);
}

export async function startMission(words) {
  const operator_name = await requireName();
  return post(`${BASE}/missions`, { schema: "hive.mission_request/v1", request_id: makeId("req"), words, operator_name });
}

export async function answerQuestion(question, words) {
  const operator_name = await requireName();
  return post(`${MISSION}/clarify`, { schema: "hive.question_answer/v1", question_id: question.question_id, words, operator_name });
}

/** when: "now" holds the robots and plans again, "next_stage" waits until the running stage is over. */
export async function sendMessage(words, when) {
  const operator_name = await requireName();
  return post(`${MISSION}/messages`, {
    schema: "hive.operator_message/v1",
    message_id: makeId("msg"),
    words,
    when,
    operator_name,
  });
}

async function decide(plan, decision, extra) {
  const operator_name = await requireName();
  return post(`${MISSION}/approval`, {
    schema: "hive.approval/v1",
    plan_version: plan.plan_version,
    digest: plan.digest,
    decision,
    operator_name,
    ...extra,
  });
}

export async function approvePlan(plan, { allow, watcherName }) {
  if (!watcherName?.trim()) throw new TypeError("An approval needs the name of the person at the physical stop.");
  return decide(plan, "approve", { allow, watcher_name: watcherName });
}
export const editPlan = (plan, words) => decide(plan, "edit", { words });
export const rejectPlan = (plan, words) => decide(plan, "reject", words ? { words } : {});

export const suspendMission = (words) => act(`${MISSION}/suspend`, words);
export const resumeMission = () => act(`${MISSION}/resume`);
export const endMission = (words) => act(`${MISSION}/end`, words);
export const stepDone = (taskId, words) => act(`${MISSION}/steps/${part(taskId)}/done`, words);

export async function stepCannot(taskId, words) {
  if (!words?.trim()) throw new TypeError("A step that cannot be done needs words that say why.");
  return act(`${MISSION}/steps/${part(taskId)}/cannot`, words);
}

export async function answerHandUp(attemptId, { kind, words, extraTries }) {
  const operator_name = await requireName();
  const body = {
    schema: "hive.answer/v1",
    answer_id: makeId("ans"),
    attempt_id: attemptId,
    kind,
    answered_by: "lead",
    operator_name,
  };
  if (words) body.words = words;
  if (extraTries) body.extra_tries = extraTries;
  return post(`${MISSION}/hand-ups/${part(attemptId)}/answer`, body);
}

export const releaseDeck = () => act(`${BASE}/leases/mule_deck/release`);
export const releaseMotion = () => act(`${BASE}/leases/motion/release`);

/** Kept pictures have an oldest age, a live feed has an end. The page takes only the one that fits. */
export async function askView({ target, robotId, cameraKind, live, seconds, maxAgeS }) {
  const operator_name = await requireName();
  const body = { schema: "hive.view_request/v1", request_id: makeId("view"), operator_name, target, live: Boolean(live) };
  if (robotId) body.robot_id = robotId;
  if (cameraKind) body.camera_kind = cameraKind;
  if (live) body.seconds = seconds;
  else if (maxAgeS) body.max_age_s = maxAgeS;
  return request("POST", `${BASE}/views`, { body });
}

export const pictureUrl = (missionId, id) => `${BASE}/missions/${part(missionId)}/frames/${part(id)}`;
export const exportUrl = (missionId) => `${BASE}/missions/${part(missionId)}/export`;
