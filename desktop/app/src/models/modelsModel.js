// Pure rules of the Models page: the groups of jobs, when a model may change, and the page a form becomes.
import candidates from "../../../models/candidates.json";
import { values } from "../api/words.js";

/* The same as CAMPUS_URL in desktop/common/hive_common/model_services.py. */
export const CAMPUS_URL = "https://llm-api.arc.vt.edu/api/v1";

const campusLast = (candidate) => (candidate.address === CAMPUS_URL ? 0 : 1);

/** The candidates of one job from the table of the model tests, campus models first. */
export const candidatesFor = (job) => candidates.filter((c) => c.job === job).sort((a, b) => campusLast(a) - campusLast(b));

/** The form after a candidate was picked. A campus model has its thinking level in its name. */
export function withCandidate(form, { model, address }) {
  const runs_on = address === CAMPUS_URL ? "campus" : "cloud";
  // Without an address in the table a typed one stays, but never the campus address: this model is not there.
  const endpoint = address ?? (form.endpoint === CAMPUS_URL ? "" : form.endpoint);
  const next = { ...form, model_id: model, endpoint, runs_on, thinking: "" };
  return model === form.model_id ? next : { ...next, vendor: "", data_terms: "", ends_on: "" };
}

export const GROUPS = [
  ["Robot brain", ["decide"]],
  ["Looking", ["look"]],
  ["Action check", ["veto"]],
  ["Done judge", ["done_judge"]],
  ["Planner", ["planner"]],
  ["Perception", ["cloud_perception"]],
  ["Composer", ["code_reader", "code_checker", "prompt_writer"]],
];

/* The same jobs as in the rule of contracts/executive/model_slot.schema.json. */
const OFF_DESKTOP = ["decide", "look", "veto", "done_judge", "planner"];

/* The team's graphics card answers at one of these addresses, whatever place somebody picks. */
const ON_DESKTOP = /^https?:\/\/(localhost|127\.[\d.]+|0\.0\.0\.0|\[::1\])(?=[:/]|$)/i;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const OPTIONAL = ["thinking", "vendor", "data_terms", "ends_on"];

/** Every job of the list stands in one group, with or without a model. */
export function groupSlots(slots) {
  const grouped = GROUPS.flatMap(([, jobs]) => jobs);
  const all = [...values("executive:model_job").map((entry) => entry.value), ...slots.map((slot) => slot.job)];
  const other = [...new Set(all)].filter((job) => !grouped.includes(job));
  const groups = other.length > 0 ? [...GROUPS, ["Other", other]] : GROUPS;
  return groups.map(([title, jobs]) => ({ title, jobs, slots: slots.filter((slot) => jobs.includes(slot.job)) }));
}

/** null, or why models cannot change now. A plan is approved for its models. */
export function lockReason(mission) {
  // Before the first mission the Executive answers with a state that has no mission in it.
  if (!mission?.state || mission.state === "ended" || mission.state === "suspended") return null;
  return "A mission is open. Models change when it has ended or is suspended.";
}

export const mayRunOnDesktop = (job) => !OFF_DESKTOP.includes(job);

export const placesFor = (job) =>
  values("executive:model_place").map((entry) => entry.value).filter((place) => place !== "desktop" || mayRunOnDesktop(job));

/** The text fields of the form, filled from a slot or empty. */
export function formFrom(job, slot, robotId) {
  const { endpoint = "", model_id = "", thinking = "", runs_on = "", vendor = "", data_terms = "", ends_on = "", consent } = slot ?? {};
  const place = placesFor(job).includes(runs_on) ? runs_on : "";
  const form = { job, robotId, endpoint, model_id, thinking, runs_on: place, vendor, data_terms, ends_on, consent };
  // A new choice of a job with campus candidates starts at the campus service, so that nobody has to look it up.
  if (!model_id && candidatesFor(job)[0]?.address === CAMPUS_URL) return { ...form, endpoint: CAMPUS_URL, runs_on: "campus" };
  return form;
}

/** null, or what is still missing before the form can be sent. */
export function formProblem(form) {
  if (!form.model_id.trim()) return "Type the exact name of the model.";
  if (!/^https?:\/\/[^ ]+$/.test(form.endpoint.trim())) return "Type the address of the service. It starts with https://.";
  if (!mayRunOnDesktop(form.job) && ON_DESKTOP.test(form.endpoint.trim())) {
    return "This is an address on the desktop. Agent models stay off its graphics card.";
  }
  if (!placesFor(form.job).includes(form.runs_on)) return "Pick where the model runs.";
  if (form.job === "cloud_perception" && !form.consent) return "Somebody must first agree that pictures go to Google.";
  return null;
}

export function slotBody(form, name) {
  const body = {
    schema: "hive.model_slot/v1",
    job: form.job,
    endpoint: form.endpoint.trim(),
    model_id: form.model_id.trim(),
    runs_on: form.runs_on,
    chosen_by: name,
  };
  if (form.robotId) body.robot_id = form.robotId;
  for (const field of OPTIONAL) {
    const text = (form[field] ?? "").trim();
    if (text) body[field] = text;
  }
  if (form.consent) body.consent = form.consent;
  return body;
}

/** "2027-01-14" -> "14 Jan 2027". Taken apart as text, because a Date would move the day in some time zones. */
export function dayText(day) {
  const [year, month, date] = day.split("-").map(Number);
  return `${date} ${MONTHS[month - 1]} ${year}`;
}

const two = (n) => String(n).padStart(2, "0");

/** The local day of a time in seconds, as "2027-01-14". */
export function dayOf(at) {
  const d = new Date(at * 1000);
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

/** The sentence about the end day of a model. */
export function endText(endsOn, now) {
  const over = endsOn < dayOf(now);
  return over ? `This model ended on ${dayText(endsOn)}. Choose another one.` : `This model ends on ${dayText(endsOn)}.`;
}

export const startText = (start) => (Array.isArray(start) ? `${start[0]} to ${start[1]}` : String(start ?? "not reported"));
