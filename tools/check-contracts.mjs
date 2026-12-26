// Checks the shared pages in contracts/ (rules: contracts/README.md): schemas, closed lists, examples, routes, topics,
// ROS 2 definitions, the mission played through as messages, and the cases in which something goes wrong.
// Usage: node tools/check-contracts.mjs [part ...]    (no part = all)
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import Ajv from 'ajv/dist/2020.js';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const dir = path.join(root, 'contracts');
const PARTS = ['package', 'onboarding', 'perception', 'executive', 'gateway'];
const only = process.argv.slice(2);
const LABEL = ['decided', 'draft', 'proposed'], PRE = 'https://hive.local/';
const err = [], warn = [];
const E = (w, m) => err.push(`${w}: ${m}`), W = (w, m) => warn.push(`${w}: ${m}`);
const read = f => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch (e) { E(rel(f), `not valid JSON: ${e.message}`); return null; } };
const rel = f => path.relative(dir, f).replaceAll('\\', '/');
const files = (d, re) => fs.existsSync(d) ? fs.readdirSync(d).filter(f => re.test(f)).sort().map(f => path.join(d, f)) : [];

// the blocks of the flowchart that send and read the pages
const blocks = new Set(Object.keys(read(path.join(dir, 'blocks.json')) ?? {}));
function src(where, s) {
  for (const x of [].concat(s ?? [])) if (!/^(https?:|CLAUDE\.md)/.test(x) && !/^[^:]+:\d+(-\d+)?/.test(x)) E(where, `source "${x}" is not path:line`);
}
function mark(where, o, label = o['x-label'] ?? o.label, from = o['x-src'] ?? o.src, why = o['x-why'] ?? o.why) {
  if (!LABEL.includes(label)) return E(where, `label "${label}"`);
  if (label === 'proposed' ? !why : !from) E(where, label === 'proposed' ? 'a proposed entry needs "why"' : `a ${label} entry needs "src"`);
  src(where, from);
}

// 1. closed lists
const lists = {};
for (const p of PARTS) {
  const f = path.join(dir, p, 'lists.json'); if (!fs.existsSync(f)) { W(p, 'no lists.json'); continue; }
  for (const [k, l] of Object.entries(read(f) ?? {})) {
    const w = `${p}/lists.json ${k}`; const seen = new Set();
    if (!l.what) E(w, 'no "what"');
    for (const v of l.values ?? []) { if (seen.has(v.value)) E(w, `"${v.value}" twice`); seen.add(v.value); if (!v.means) E(w, `"${v.value}" has no "means"`); mark(`${w}.${v.value}`, v); }
    if (!seen.size) E(w, 'no values');
    lists[`${p}:${k}`] = { ...l, set: seen, used: 0 };
  }
}

// 2. schemas
const ajv = new Ajv({ allErrors: true, strict: true, strictRequired: false, strictTypes: 'log', allowUnionTypes: true, logger: { log() {}, warn: m => W('schema', String(m).slice(0, 160)), error: m => E('schema', String(m).slice(0, 160)) } });
for (const k of ['x-from', 'x-to', 'x-carrier', 'x-label', 'x-src', 'x-why', 'x-note', 'x-task']) ajv.addKeyword({ keyword: k });
ajv.addKeyword({ keyword: 'x-list', type: 'string', error: { message: c => `is not in the list ${c.schema}` }, validate: (name, v) => { const l = lists[name]; if (!l) return only.length > 0; return l.set.has(v); } });
const schemas = {};
for (const p of PARTS) for (const f of files(path.join(dir, p), /\.schema\.json$/)) {
  const s = read(f); if (!s) continue;
  const key = path.basename(f, '.schema.json');
  if (!s.$id) { E(rel(f), 'no "$id"'); continue; }
  const id = (/^https:\/\/hive\.local\/(hive\.[a-z0-9_]+\/v\d+)$/.exec(s.$id) ?? [])[1];
  if (!id) { E(rel(f), `"$id" must look like https://hive.local/hive.goal/v1, not ${s.$id}`); continue; }
  if (schemas[id]) { E(rel(f), `the name ${id} is used twice`); continue; }
  if (s.properties?.schema && s.properties.schema.const !== id) E(rel(f), `field "schema" must have "const": "${id}"`);
  schemas[id] = { part: p, key, file: f, s };
  try { ajv.addSchema(s); } catch (e) { E(rel(f), e.message.slice(0, 200)); }
}
const count = { decided: 0, draft: 0, proposed: 0 };
function walk(where, s, top) {
  if (!s || typeof s !== 'object') return;
  if (s.$ref && !/^(\/hive\.|#)/.test(s.$ref)) E(where, `"$ref" is "/hive.<name>/v<n>" or "#/$defs/<name>", not "${s.$ref}"`);
  if (s.$ref?.startsWith('/')) { const r = schemas[s.$ref.slice(1)]; if (r) r.used = true; else (only.length ? W : E)(where, `points to the unknown shape ${s.$ref}`); }
  if (s['x-list']) { const l = lists[s['x-list']]; if (!l) (only.length && !only.includes(s['x-list'].split(':')[0]) ? W : E)(where, `list "${s['x-list']}" does not exist`); else l.used++; }
  if (s.properties) {
    if (s.additionalProperties !== false && s.unevaluatedProperties !== false && !s['x-note']) E(where, 'allows unknown fields; set "additionalProperties": false, or say why in "x-note"');
    for (const r of s.required ?? []) if (!(r in s.properties)) E(where, `required field "${r}" is not described`);
    for (const [k, v] of Object.entries(s.properties)) {
      const w = `${where}.${k}`;
      if (!/^[a-z][a-z0-9_]*$/.test(k)) E(w, 'a field name is lower case with underscores');
      if (k !== 'schema') { if (!v.description) E(w, 'no "description"'); mark(w, v); if (count[v['x-label']] !== undefined) count[v['x-label']]++; }
      walk(w, v);
    }
  }
  for (const k of ['items', 'additionalProperties', 'not', 'if', 'then', 'else', 'contains']) if (s[k] && typeof s[k] === 'object') walk(`${where}[${k}]`, s[k]);
  for (const k of ['oneOf', 'anyOf', 'allOf', 'prefixItems']) (s[k] ?? []).forEach((x, i) => walk(`${where}[${k} ${i}]`, x));
  for (const [k, v] of Object.entries(s.$defs ?? {})) walk(`${where}#${k}`, v);
}
for (const { s, file } of Object.values(schemas)) {
  const w = rel(file);
  for (const k of ['title', 'description', 'x-carrier']) if (!s[k]) E(w, `no "${k}"`);
  mark(w, s);
  for (const k of ['x-from', 'x-to']) { if (![].concat(s[k] ?? []).length) E(w, `no "${k}"`); for (const b of [].concat(s[k] ?? [])) if (!blocks.has(b)) E(w, `${k} names the unknown block "${b}"`); }
  walk(w, s, true);
}
const compiled = {};
for (const id of Object.keys(schemas)) { try { compiled[id] = ajv.getSchema(PRE + id); if (!compiled[id]) throw new Error('did not compile'); } catch (e) { (only.length && /resolve reference/.test(e.message) ? W : E)(rel(schemas[id].file), e.message.slice(0, 240)); } }
const byKey = Object.fromEntries(Object.entries(schemas).map(([id, x]) => [`${x.part}/${x.key}`, id]));

// A plan's digest is SHA-256 over the plan without its digest, as canonical JSON (RFC 8785): keys sorted, no spaces, numbers in their shortest form.
const canon = x => Array.isArray(x) ? `[${x.map(canon)}]` : x && typeof x === 'object' ? `{${Object.keys(x).sort().map(k => `${JSON.stringify(k)}:${canon(x[k])}`)}}` : JSON.stringify(x);
const planDigest = ({ digest, ...plan }) => crypto.createHash('sha256').update(canon(plan)).digest('hex');
function digests(w, x) {
  if (!x || typeof x !== 'object') return;
  if (x.schema === 'hive.plan/v1' && x.digest !== planDigest(x)) E(w, `the digest of plan ${x.plan_version} must be ${planDigest(x)}`);
  Object.values(x).forEach(v => digests(w, v));
}

// 3. examples
const said = v => (v.errors ?? []).slice(0, 3).map(e => `${e.instancePath || '/'} ${e.message}${e.params?.additionalProperty ? ` (${e.params.additionalProperty})` : ''}`).join('; ');
const good = {}, badCount = {};
for (const p of PARTS) for (const [sub, want] of [['examples', true], ['examples/bad', false]]) for (const f of files(path.join(dir, p, sub), /\.json$/)) {
  const key = `${p}/${path.basename(f, '.json').split('--')[0]}`, id = byKey[key];
  if (!id) { E(rel(f), `no schema ${key}`); continue; }
  const d = read(f); const v = compiled[id]; if (d === null || !v) continue;
  const ok = v(d);
  if (want) digests(rel(f), d);
  if (want && !ok) E(rel(f), said(v)); if (!want && ok) E(rel(f), 'should be refused but passes');
  (want ? good : badCount)[key] = ((want ? good : badCount)[key] ?? 0) + 1;
}
for (const k of Object.keys(byKey)) { if (!good[k]) E(k, 'no good example'); if (!badCount[k]) W(k, 'no bad example'); }

// 4. routes and topics
const routes = [], topics = [];
for (const p of PARTS) {
  for (const r of (fs.existsSync(path.join(dir, p, 'routes.json')) ? read(path.join(dir, p, 'routes.json')) : []) ?? []) {
    const w = `${p}/routes.json ${r.method} ${r.path}`;
    if (!/^(GET|PUT|POST|DELETE)$/.test(r.method) || !/^\//.test(r.path ?? '')) E(w, 'needs "method" and "path"');
    for (const k of ['program', 'what']) if (!r[k]) E(w, `no "${k}"`);
    for (const k of ['body', 'answer']) if (r[k] && /^hive\./.test(r[k]) && !schemas[r[k]]) E(w, `${k} names the unknown schema ${r[k]}`);
    if (r.body && !/^hive\./.test(r.body)) W(w, `body "${r.body}" has no schema`);
    mark(w, r); const same = routes.find(x => x.program === r.program && x.method === r.method && x.path === r.path); if (same) E(w, `also in ${same.part}`);
    routes.push({ part: p, ...r });
  }
  for (const t of (fs.existsSync(path.join(dir, p, 'topics.json')) ? read(path.join(dir, p, 'topics.json')) : []) ?? []) {
    const w = `${p}/topics.json ${t.name}`;
    if (!/^[/~]/.test(t.name ?? '')) E(w, 'a ROS 2 name starts with "/" or "~"');
    for (const k of ['kind', 'type', 'bus', 'what']) if (!t[k]) E(w, `no "${k}"`);
    if (t.name?.split('/').some(x => /-/.test(x) && !/^[<{]/.test(x))) E(w, 'a ROS 2 name cannot hold a hyphen');
    mark(w, t); const same = topics.find(x => x.name === t.name && x.bus === t.bus); if (same) E(w, `also in ${same.part}`);
    topics.push({ part: p, ...t });
  }
}

// 5. ROS 2 definitions
const BUILTIN = /^(bool|byte|char|float32|float64|u?int(8|16|32|64)|string|wstring)(<=\d+)?$/;
const OTHER = /^(std_msgs|geometry_msgs|sensor_msgs|nav_msgs|builtin_interfaces|shape_msgs|visualization_msgs|unique_identifier_msgs|tf2_msgs|diagnostic_msgs|std_srvs|control_msgs)\/(msg\/)?[A-Z]\w+$/;
const own = new Set(), ros = [];
for (const p of PARTS) for (const f of files(path.join(dir, p, 'msg'), /\.msg$/)) { const n = path.basename(f, '.msg'); if (own.has(n)) E(rel(f), 'message name used twice'); own.add(n); }
for (const p of PARTS) for (const [k, re] of [['msg', /\.msg$/], ['srv', /\.srv$/]]) for (const f of files(path.join(dir, p, k), re)) {
  const name = path.basename(f, '.' + k), text = fs.readFileSync(f, 'utf8'), w = rel(f);
  if (!/^[A-Z][A-Za-z0-9]*$/.test(name)) E(w, 'name must be CamelCase');
  const cuts = text.split('\n').filter(l => l.trim() === '---').length; if (cuts !== (k === 'srv' ? 1 : 0)) E(w, `${cuts} "---" lines`);
  let seen = new Set();
  text.split('\n').forEach((l, i) => {
    const s = l.replace(/#.*$/, '').trim(); if (s === '---') { seen = new Set(); return; } if (!s) return;
    const c = /^(\S+)\s+([A-Z][A-Z0-9_]*)\s*=\s*(.+)$/.exec(s); if (c) { if (!BUILTIN.test(c[1])) E(`${w}:${i + 1}`, `constant of type ${c[1]}`); return; }
    const m = /^(\S+?)(\[(<=)?\d*\])?\s+(\S+)(\s+.+)?$/.exec(s); if (!m) return E(`${w}:${i + 1}`, `cannot read "${s}"`);
    const t = m[1].replace(/^hive_interfaces\/(msg\/)?/, '');
    if (!BUILTIN.test(t) && !OTHER.test(t) && !own.has(t)) E(`${w}:${i + 1}`, `unknown type ${m[1]}`);
    if (!/^[a-z](?:_?[a-z0-9]+)*$/.test(m[4])) E(`${w}:${i + 1}`, `field name "${m[4]}"`);
    if (seen.has(m[4])) E(`${w}:${i + 1}`, `field "${m[4]}" twice`); seen.add(m[4]);
    if (!/#/.test(l) && !/#/.test(text.split('\n')[i - 1] ?? '')) W(`${w}:${i + 1}`, `field "${m[4]}" has no comment`);
  });
  ros.push({ part: p, kind: k, name, file: w });
}
for (const t of topics) { const m = /^hive_interfaces\/(msg|srv)\/(\w+)$/.exec(t.type ?? ''); if (m && !ros.some(r => r.kind === m[1] && r.name === m[2])) E(`${t.part}/topics.json ${t.name}`, `no definition for ${t.type}`); }

// 6. the mission played through, and the cases in which something goes wrong. A case starts from the good mission and leaves it after the line "after".
const readLines = f => fs.existsSync(f) ? fs.readFileSync(f, 'utf8').split('\n').filter(l => l.trim()).map((l, i) => { try { return JSON.parse(l); } catch (e) { E(`${rel(f)}:${i + 1}`, e.message); return {}; } }) : [];
const mission = readLines(path.join(dir, 'mission', 'mission.jsonl')), casesFile = path.join(dir, 'mission', 'cases.json'), cases = (fs.existsSync(casesFile) ? read(casesFile) : []) ?? [];
const tmpl = p => new RegExp('^' + p.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\\?[{<][^}>]+[}>]/g, '[^/ ]+') + '$');
const R = routes.map(r => [r.method, tmpl(r.path)]), T = topics.map(t => tmpl(t.name));
function shapes(lines, where, last = -1) {
  lines.forEach((m, i) => {
    const w = where(m, i); if (!(m.t >= last)) E(w, `t goes back to ${m.t}`); last = m.t;
    for (const k of ['step', 'from', 'to']) if (!blocks.has(m[k])) E(w, `${k} "${m[k]}" is not a block`);
    const c = String(m.carrier ?? ''), h = /^(GET|PUT|POST|DELETE)\s+(\S+)$/.exec(c);
    if (h ? !R.some(([a, re]) => a === h[1] && re.test(h[2].split('?')[0])) : c.startsWith('/') ? !T.some(re => re.test(c)) : !/^file /.test(c)) E(w, `carrier "${c}" is on no page`);
    if (!m.note) E(w, 'no note');
    if (m.schema && !/^hive_interfaces\//.test(m.schema)) { const v = compiled[m.schema]; if (!v) E(w, `unknown schema ${m.schema}`); else if (!v(m.body)) E(w, `${m.schema}: ${said(v)}`); }
    digests(w, m.body);
  });
}
if (!only.length) {
  shapes(mission, (m, i) => { if (m.n !== i + 1) E(`mission.jsonl:${i + 1}`, `n is ${m.n}`); return `mission.jsonl:${i + 1}`; });
  const ids = new Set();
  for (const c of cases) {
    const w = `cases.json ${c.id}`; if (!/^[a-z0-9-]+$/.test(c.id ?? '') || ids.has(c.id)) E(w, 'needs its own id of small letters, digits and hyphens'); ids.add(c.id);
    for (const k of ['title', 'what', 'ends']) if (!c[k]) E(w, `no "${k}"`);
    if (!(c.after >= 1 && c.after <= mission.length)) E(w, `"after" is ${c.after}`);
    for (const b of c.blocks ?? []) if (!blocks.has(b)) E(w, `"${b}" is not a block`); if (!c.blocks?.length) E(w, 'no "blocks"');
    if (!c.lines?.length) E(w, 'no lines'); else shapes(c.lines, (m, i) => `${w} line ${i + 1}`, mission[c.after - 1]?.t ?? -1);
  }
}

// 7. the order: goals, rights, states and proofs must follow each other as the pages say
const ZERO = (mission.find(m => m.body?.schema === 'hive.log_event/v1')?.body.at ?? 0) - (mission.find(m => m.body?.schema === 'hive.log_event/v1')?.t ?? 0);
function order(L, where, whole) {
  const NEXT = { '': ['submitted', 'rejected'], submitted: ['working', 'canceled', 'rejected', 'failed'], working: ['working', 'input_required', 'completed', 'failed', 'canceled'], input_required: ['working', 'failed', 'canceled'] };
  const goals = {}, state = {}, proofs = {}, held = {}, seen = {}, told = {}, plans = {}, approved = {}; let seq = 0;
  const mover = r => Object.values(held).some(g => g.resource === 'motion' && g.robot_id === r);
  L.forEach((m, i) => {
    const w = where(m, i), b = m.body ?? {}, id = b.attempt_id;
    const proof = b.schema === 'hive.proof/v1' ? b : b.message?.schema === 'hive.proof/v1' ? b.message : null;
    // What the Executive tells each agent about the mission. The epoch goes up with every suspend and stays the same at Resume.
    if (b.schema === 'hive.session/v1') {
      const r = b.robot_id, old = told[r], said = m.note?.match(/(rover|mule|drone)-\d\d/)?.[0]; if (said && said !== r) E(w, `the note names ${said}, the message is for ${r}`);
      if (old && b.mission_id && old.mission_id === b.mission_id) {
        if (b.suspended && !old.suspended && !(b.mission_epoch > old.mission_epoch)) E(w, `the mission epoch must go up with a suspend, it stays ${b.mission_epoch}`);
        if (b.suspended === old.suspended && b.executive_epoch === old.executive_epoch && b.mission_epoch !== old.mission_epoch) E(w, `the mission epoch goes from ${old.mission_epoch} to ${b.mission_epoch} without a suspend`);
        if (!b.suspended && old.suspended && b.mission_epoch !== old.mission_epoch) E(w, `Resume keeps the mission epoch ${old.mission_epoch}, it says ${b.mission_epoch}`);
      }
      if (r) told[r] = b;
    }
    // Goals of plan version 2 are called m12.r2.…, and go out only after that plan was approved or changed by code under an earlier approval.
    for (const x of [b, b.message, b.plan]) {
      if (x?.schema === 'hive.plan/v1') { if (plans[x.plan_version] && plans[x.plan_version].digest !== x.digest) E(w, `plan ${x.plan_version} has two digests`); if (x.made_at < ZERO || x.made_at > ZERO + m.t + 1) E(w, `plan ${x.plan_version} was made outside the mission`); for (const [v, o] of Object.entries(plans)) if (+v !== x.plan_version && o.digest === x.digest) E(w, `plans ${v} and ${x.plan_version} have the same digest`); plans[x.plan_version] = x; }
      if (x?.schema === 'hive.approval/v1') { if (plans[x.plan_version]?.digest !== x.digest) E(w, `the approval of plan ${x.plan_version} does not fit the plan that was shown`); if (x.decision === 'approve') approved[x.plan_version] = true; }
    }
    if (b.schema === 'hive.log_event/v1' && Math.abs(b.at - ZERO - m.t) > 0.5) E(w, `written at ${(b.at - ZERO).toFixed(1)} s, sent at ${m.t} s`);
    if (b.schema === 'hive.mission_state/v1' && b.last_event < seq) E(w, `the state ends at log event ${b.last_event}, but ${seq} was sent`);
    if (b.schema === 'hive.goal/v1') {
      if (goals[id]) E(w, `a second goal for ${id}`); goals[id] = b; state[id] = '';
      const s = told[b.robot_id], v = +(/\.r(\d+)\./.exec(id)?.[1] ?? 0);
      if (Object.values(told).some(x => x.suspended)) E(w, `${id} goes out while an agent still knows the mission as suspended`);
      if (s && s.mission_epoch !== b.mission_epoch) E(w, `${id} has mission epoch ${b.mission_epoch}, the agent of ${b.robot_id} knows ${s.mission_epoch}`);
      if (!approved[v] && !plans[v]?.change) E(w, `${id} goes out, but plan ${v} is not approved`);
    }
    if (b.schema === 'hive.status/v1') {
      if (!goals[id]) E(w, `a status for ${id}, which got no goal`);
      if (!(NEXT[state[id] ?? ''] ?? []).includes(b.state)) E(w, `${id} goes from "${state[id]}" to "${b.state}"`);
      if (b.state === 'working') for (const r of goals[id]?.needs ?? []) if (!Object.values(held).some(g => g.resource === r && g.holder === id) && !L.some((x, j) => j > i && x.body?.resource === r && x.body?.holder === id)) E(w, `${id} works without the right "${r}"`);
      if (b.state === 'completed' && goals[id]?.kind !== 'observe' && !proofs[id]) E(w, `${id} is done before its proof`);
      state[id] = b.state;
    }
    if (b.schema === 'hive.grant/v1') {
      const o = Object.values(held).find(g => g.resource === b.resource && g.grant_id !== b.grant_id);
      if (o) E(w, `${b.grant_id} is given while ${o.robot_id} still holds ${o.grant_id}`);
      if (!goals[b.holder] && !/^composer:/.test(b.holder)) E(w, `${b.grant_id} goes to ${b.holder}, which got no goal`);
      held[b.grant_id] = b;
    }
    if (['hive.heartbeat/v1', 'hive.hello/v1'].includes(b.schema)) for (const g of Object.values(held)) if (g.robot_id === b.robot_id && !(b.grants_held ?? []).includes(g.grant_id)) delete held[g.grant_id];
    if (/^POST \/api\/exec\/leases\/\w+\/release$/.test(m.carrier)) for (const g of Object.values(held)) if (m.carrier.split('/')[4] === g.resource) delete held[g.grant_id];
    if (b.schema === 'hive.observation/v1' && b.observation_id) { if (seen[b.observation_id] && m.to === 'perception.observation') E(w, `${b.observation_id} is stored twice`); seen[b.observation_id] ??= b; }
    if (proof) {
      if (b.schema === 'hive.proof/v1') proofs[id] = proof;
      const asked = goals[proof.attempt_id];
      for (const c of proof.checks) {
        if (asked && asked.kind !== 'observe' && ![...asked.success ?? [], ...asked.pre ?? [], ...asked.hold ?? []].some(x => x.pred === c.check.pred)) E(w, `the proof answers "${c.check.pred}", which the goal does not ask`);
        for (const e of c.evidence ?? []) {
          if (e.observation_id && !seen[e.observation_id]) E(w, `the proof rests on ${e.observation_id}, which is not stored yet`);
          if (e.observation_id && seen[e.observation_id] && Math.abs(seen[e.observation_id].captured_at - e.captured_at) > 0.01) E(w, `${e.observation_id} was taken at another time than the proof says`);
          if (c.verdict === 'proved' && c.anchor_at && e.captured_at < c.anchor_at) E(w, `"${c.check.pred}" rests on a view older than its event`);
        }
      }
      if (b.schema === 'hive.proof/v1' && asked) for (const x of asked.success ?? []) if (x.prover === 'self' && !proof.checks.some(c => c.check.pred === x.pred)) E(w, `the proof leaves out "${x.pred}"`);
    }
    if (b.schema === 'hive.log_event/v1' && b.seq) { if (b.seq <= seq) E(w, `log event ${b.seq} after ${seq}`); seq = b.seq; }
    const drives = /cmd_vel|follow_joint_trajectory|gripper_cmd/.test(m.carrier) || (b.schema === 'hive.flight_command/v1' && !['land', 'hold'].includes(b.kind) && !['land', 'hold'].includes(b.command?.kind));
    const r = /\/(rover|mule|drone)_(\d\d)\//.exec(m.carrier), robot = r ? `${r[1]}-${r[2]}` : goals[b.attempt_id]?.robot_id ?? held[b.grant_id]?.robot_id;
    if (drives && robot && !mover(robot)) E(w, `${robot} moves without the right to move`);
  });
  if (!whole) return;
  for (const g of Object.values(held)) E('mission.jsonl', `${g.grant_id} is never given back`);
  for (const [id, s] of Object.entries(state)) if (NEXT[s]) E('mission.jsonl', `${id} ends in the state "${s}"`);
}
if (!only.length && mission.length && !err.length) {
  order(mission, m => `mission.jsonl:${m.n}`, true);
  for (const c of cases) order([...mission.slice(0, c.after), ...c.lines], (m, i) => i < c.after ? `mission.jsonl:${m.n}` : `cases.json ${c.id} line ${i - c.after + 1}`);
}

const use = f => !only.length || only.some(p => f.startsWith(p));
const e2 = err.filter(use), w2 = warn.filter(use);
e2.slice(0, 60).forEach(x => console.log('ERROR ' + x)); w2.slice(0, 25).forEach(x => console.log('warn  ' + x));
if (e2.length > 60) console.log(`... and ${e2.length - 60} more errors`);
const unused = Object.entries(lists).filter(([, l]) => !l.used).map(([k]) => k);
if (!only.length && unused.length) console.log('lists no schema uses: ' + unused.join(', '));
console.log(`${Object.keys(schemas).length} schemas, ${Object.keys(lists).length} lists, ${routes.length} routes, ${topics.length} topics and services, ${ros.length} ROS 2 definitions, ${Object.values(good).reduce((a, b) => a + b, 0)} good and ${Object.values(badCount).reduce((a, b) => a + b, 0)} bad examples, ${mission.length} mission lines, ${cases.length} cases with ${cases.reduce((a, c) => a + (c.lines?.length ?? 0), 0)} lines`);
console.log(`fields: ${count.decided} decided, ${count.draft} draft, ${count.proposed} proposed`);
console.log(`${e2.length} errors, ${w2.length} warnings`);
process.exit(e2.length ? 1 : 0);
