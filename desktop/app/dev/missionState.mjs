// The Executive of the play server: works out the mission state from the played lines and answers the person's buttons.
import { FINAL, endPoints, newTasks, picturesIn, spareTasks, statusWords, summaryOf, taskOf } from "./script.mjs";

const clip = (words) => (words.length > 300 ? `${words.slice(0, 297)}...` : words);
const refuse = (refusal, words, more) => ({ status: 409, body: { schema: "hive.exec_refusal/v1", refusal, words, ...more } });

/**
 * script: { accept(method, path, body), pause(), resume() } of the player.
 * notReady(): one sentence for each robot that keeps Resume closed. onEvent(row): a new row of the log.
 */
export function createMissionState({ now, script, notReady = () => [], onEvent = () => {} }) {
  let s = { schema: "hive.mission_state/v1", last_event: 0, grants: [] };
  let list = null; // the script's own list of missions
  let approval = null;
  let held = null; // what a suspend outside the script has to put back
  let feeds = 0;
  const answered = new Map(); // act_id or request_id -> answer
  let pictures = []; // ids of the played observations with a kept picture
  const log = [];
  const granted = new Set();
  const rearmed = new Set(); // robots whose re-arm is in the log although the script has a row of its own for it

  const ok = (status = 200) => ({ status, body: s });
  const over = () => s.state === "ended" || s.state === "ending";

  function add(row) {
    log.push(row);
    s.last_event = row.seq;
    onEvent(row);
  }

  function write(event, words, more = {}) {
    add({ schema: "hive.log_event/v1", mission_id: s.mission_id, seq: log.length + 1, at: now(), event, words: clip(words), ...more });
  }

  function change(taskId, values) {
    s.tasks = s.tasks?.map((task) => (task.task_id === taskId ? { ...task, ...values } : task));
  }

  const task = (taskId) => s.tasks?.find((t) => t.task_id === taskId);
  const planned = (taskId) => s.plan?.tasks?.find((t) => t.task_id === taskId);

  function proved(proof, byExecutive) {
    const id = taskOf(proof.attempt_id);
    const current = task(id);
    if (!current) return;
    const plan = planned(id);
    const ended = current.attempt_state === "completed" || plan?.kind === "person";
    // A proof before the end of the attempt is about what had to be true at its start.
    if (!byExecutive || ended) change(id, { proof });
    if (!byExecutive || !ended) return;
    const spares = spareTasks(s.plan, id, s.tasks);
    if (proof.verdict === "proved") spares.forEach((spare) => change(spare, { state: "skipped" }));
    // A task with a spare look is done all the same: the look is there for exactly what stayed unproven.
    const done = proof.verdict === "proved" || (plan?.kind === "task" && spares.length > 0);
    change(id, done ? { state: "done" } : { state: "failed", reason: "PROOF_FAILED" });
  }

  const remake = () => void (s.tasks = newTasks(s.plan, s.tasks));

  const onRow = {
    plan_proposed: (e) => void (s.plan = e.message),
    plan_approved: (e) => e.message?.plan_version === s.plan?.plan_version && remake(),
    replan_approved() {
      remake();
      s.state = "executing";
    },
    person_step: (e) => change(e.task_id, { state: "running" }),
    proof: (e) => proved(e.message, true),
    released(e) {
      s.grants = s.grants.filter((g) => (e.grant_id ? g.grant_id !== e.grant_id : g.robot_id !== e.robot_id));
    },
    arena_checked: (e) => void (s.arena = e.message),
    recovery: () => void (s.state = "recovering"),
    ending: () => void (s.state = "ending"),
    suspended(e) {
      s.state = "suspended";
      s.suspend_cause = e.cause;
      if (e.robot_id) s.suspend_robot_id = e.robot_id;
      s.tasks = s.tasks?.map((t) => (FINAL.has(t.state) ? t : { ...t, state: "interrupted" }));
    },
    resume_requested() {
      s.state = "fresh_look";
      delete s.suspend_cause;
      delete s.suspend_robot_id;
    },
    ended(e) {
      s.state = "ended";
      s.end = { reason: e.end_reason, points: e.points };
    },
  };

  function applyRow(row) {
    if (row.event === "rearm_seen" && rearmed.delete(row.robot_id)) return;
    onRow[row.event]?.(row);
    add({ ...row, seq: log.length + 1 });
  }

  // The file shows the state only now and then. The app asks for it after each event, so a jump gets its missing row.
  function applySample(body) {
    const old = s;
    s = structuredClone(body);
    s.plan ??= old.plan;
    s.arena ??= old.arena;
    s.tasks = (s.tasks ?? old.tasks)?.map((t) => {
      const before = old.tasks?.find((o) => o.task_id === t.task_id && o.attempt_id === t.attempt_id);
      const again = FINAL.has(before?.state) && !FINAL.has(t.state); // a new plan has it again, so the old proof does not count
      return before?.proof && !t.proof && !again ? { ...t, proof: before.proof } : t;
    });
    for (const key of ["plan", "arena", "tasks"]) if (s[key] === undefined) delete s[key];
    s.last_event = log.length;
    if (s.plan && s.plan.plan_version !== old.plan?.plan_version) {
      write("plan_proposed", `Plan version ${s.plan.plan_version} is ready.`, { message: s.plan });
    }
    if (old.state === "awaiting_approval" && s.state === "executing" && approval) {
      const { operator_name } = approval;
      write("plan_approved", `${operator_name} approved plan version ${s.plan.plan_version}.`, { operator_name, message: approval });
    }
  }

  function applyStatus(body) {
    const id = taskOf(body.attempt_id);
    const known = task(id);
    change(id, { attempt_id: body.attempt_id, attempt_state: body.state, ...(body.reason && { reason: body.reason }) });
    if (body.state === "working" && known?.state === "waiting") change(id, { state: "running" });
    if (body.state === "failed") change(id, { state: "failed" });
    const own = (planned(id)?.success ?? []).every((check) => check.prover === "self");
    if (body.state === "completed" && own && known?.proof?.verdict === "proved") change(id, { state: "done" });
    s.hand_ups = (s.hand_ups ?? []).filter((h) => h.attempt_id !== body.attempt_id);
    if (body.state === "input_required" && body.hand_up) {
      s.hand_ups.push({ attempt_id: body.attempt_id, robot_id: body.robot_id, hand_up: body.hand_up });
    }
    const event = body.state === "submitted" || body.state === "rejected" ? "dispatch_receipt" : "agent_event";
    write(event, statusWords(body), { attempt_id: body.attempt_id, task_id: id, robot_id: body.robot_id, message: body });
  }

  function apply(line, { body = line.body } = {}) {
    pictures = [...new Set([...pictures, ...picturesIn(body)].reverse())].reverse(); // the newest is the last
    if (line.schema === "hive.mission_state/v1") return applySample(body);
    if (Array.isArray(body) && body[0]?.schema === "hive.mission_summary/v1") return void (list = body);
    if (!s.mission_id && line.schema !== "hive.log_event/v1") return undefined;
    if (line.schema === "hive.approval/v1") approval = body;
    if (line.schema === "hive.log_event/v1") applyRow(body);
    if (line.schema === "hive.status/v1") applyStatus(body);
    if (line.schema === "hive.proof/v1") proved(body, false);
    if (line.schema === "hive.goal/v1") {
      const { attempt_id, robot_id } = body;
      const task_id = taskOf(attempt_id);
      change(task_id, { state: "running", attempt_id, attempt_state: "submitted" });
      write("dispatch_intent", `${robot_id}: ${body.words}`, { attempt_id, task_id, robot_id, message: body });
    }
    if (line.schema === "hive.grant/v1") {
      s.grants = [...s.grants.filter((g) => g.grant_id !== body.grant_id), body];
      if (!granted.has(body.grant_id)) {
        granted.add(body.grant_id);
        const may = body.resource === "motion" ? "may move" : "may reach over the deck";
        write("grant", `${body.robot_id} ${may}.`, { grant_id: body.grant_id, robot_id: body.robot_id, message: body });
      }
    }
    return undefined;
  }

  // A stop, a held button or the Suspend button outside the script. False when no mission is under way.
  function suspend({ cause, robotId, words, name }) {
    if (!s.state || over() || s.state === "suspended") return false;
    held = { state: s.state, ...(s.tasks && { tasks: s.tasks }) };
    script.pause();
    const about = { cause, ...(robotId && { robot_id: robotId }) };
    onRow.suspended(about);
    write("suspended", words, { ...about, ...(name && { operator_name: name }) });
    return true;
  }

  function resume(body, path) {
    if (s.state !== "suspended") return refuse("wrong_state", "The mission is not suspended.");
    const open = notReady();
    if (open.length) return refuse("robot_not_ready", clip(open.join(" ")));
    if (!held) return script.accept("POST", path, body) ? ok() : refuse("robot_not_ready", "Re-arm the robots or hand them back first.");
    onRow.resume_requested();
    Object.assign(s, held);
    held = null;
    write("resume_requested", `${body.operator_name} pressed Resume.`, { operator_name: body.operator_name });
    script.resume();
    return ok();
  }

  function finish(end_reason, words, name) {
    script.pause();
    held = null;
    onRow.resume_requested();
    onRow.ending();
    s.tasks = s.tasks?.map((t) => (FINAL.has(t.state) ? t : { ...t, state: "skipped" }));
    s.grants = [];
    write("ending", `${words} The end checklist begins.`, { operator_name: name });
    const points = endPoints();
    onRow.ended({ end_reason, points });
    write("ended", words, { end_reason, points });
    return ok();
  }

  function decide(body, path) {
    if (s.state !== "awaiting_approval") return refuse("wrong_state", "No plan waits for an approval.");
    const { plan_version, digest } = s.plan;
    if (body.plan_version !== plan_version || body.digest !== digest) {
      return refuse("plan_changed", `The plan changed. Version ${plan_version} is valid now.`, { plan_version });
    }
    if (body.decision === "edit") return refuse("planner_down", "The play server has only this plan. Approve it or reject it.");
    if (body.decision === "approve") return script.accept("POST", path, body) ? ok() : refuse("wrong_state", "The script is not there yet.");
    const words = `${body.operator_name} rejected plan version ${plan_version}.`;
    write("plan_approved", words, { operator_name: body.operator_name, message: body });
    return finish("plan_rejected", words, body.operator_name);
  }

  function step(taskId, act, body, path) {
    if (task(taskId)?.state !== "running" || planned(taskId)?.kind !== "person") {
      return refuse("wrong_state", "This step does not wait for a person now.");
    }
    if (act === "done") return script.accept("POST", path, body) ? ok() : refuse("wrong_state", "The script is not there yet.");
    suspend({ cause: "person_step", words: `${body.operator_name} cannot do this step: ${body.words}`, name: body.operator_name });
    return ok();
  }

  function release(resource, body) {
    const grant = s.grants.find((g) => g.resource === resource);
    if (!grant) return ok();
    const holder = s.tasks?.find((t) => t.attempt_id === grant.holder);
    if (["submitted", "working"].includes(holder?.attempt_state)) {
      return refuse("not_safe_to_free", `${grant.robot_id} still works with this right. Stop it first.`);
    }
    onRow.released(grant);
    const { grant_id, robot_id } = grant;
    write("released", `${body.operator_name} freed ${grant_id}.`, { grant_id, robot_id, operator_name: body.operator_name });
    return ok();
  }

  function view(body) {
    if (!s.mission_id || over()) return refuse("robot_not_ready", "No mission is open, so no picture is kept.");
    if (!body.live) return { status: 200, body: { pictures: pictures.slice(-2).reverse() } };
    feeds += 1;
    return { status: 200, body: { feed: `w${feeds}` } };
  }

  function start(body, path) {
    if (over()) return refuse("wrong_state", "The play server has one mission. Start it again to play it once more.");
    if (s.state) return refuse("mission_running", `Mission ${s.mission_id} runs already.`);
    return script.accept("POST", path, body) ? ok(201) : refuse("wrong_state", "The script is not there yet.");
  }

  function answer({ method, path, body }) {
    if (method === "GET") {
      if (path === "/api/exec/state") return ok();
      if (path !== "/api/exec/missions") return null;
      return { status: 200, body: s.state === "ended" ? (list ?? [summaryOf(log, s)]) : [] };
    }
    if (method !== "POST") return null;
    if (path === "/api/exec/missions") return start(body, path);
    if (path === "/api/exec/views") return view(body);
    const lease = /^\/api\/exec\/leases\/(motion|mule_deck)\/release$/.exec(path);
    if (lease) return release(lease[1], body);
    if (!path.startsWith("/api/exec/mission/")) return null;
    if (!s.state || over()) return refuse("wrong_state", "No mission is under way.");
    const [act, id, more] = path.slice("/api/exec/mission/".length).split("/");
    const name = body.operator_name;
    if (act === "approval") return decide(body, path);
    if (act === "resume") return resume(body, path);
    if (act === "steps") return step(id, more, body, path);
    if (act === "messages") return refuse("planner_down", "The play server has only this plan. It cannot plan again.");
    if (act === "suspend") {
      suspend({ cause: "lead_hold", words: `${name} suspended the mission.`, name });
      return ok();
    }
    if (act === "end") {
      return !held && script.accept("POST", path, body) ? ok() : finish("ended_by_lead", `${name} ended the mission.`, name);
    }
    return refuse("wrong_state", "No question is open.");
  }

  // A double click sends the same id again, and that changes nothing.
  function handle(request) {
    const id = request.body?.act_id ?? request.body?.request_id;
    const given = answered.get(id) ?? answer(request);
    if (id && given?.status < 300) answered.set(id, given);
    return given;
  }

  return {
    apply,
    handle,
    suspend,
    state: () => s,
    log: () => log,
    hasPicture: (id) => pictures.includes(id),
    /** A row that the script does not have, such as a re-arm outside a case. */
    note(event, words, more) {
      if (!s.mission_id || over()) return;
      if (event === "rearm_seen") rearmed.add(more.robot_id);
      write(event, words, more);
    },
  };
}
