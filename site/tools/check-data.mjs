// Checks every data file of the website. Run it after each change: node site/tools/check-data.mjs
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { anchor } from '../js/data.js'
import { chart, write } from './chart.mjs'
import { taskPages } from './task-pages.mjs'

const DATA = new URL('../data/', import.meta.url), REPO = new URL('../../', import.meta.url)
const STATES = ['verified', 'inferred', 'guessed', 'measure', 'decided']
const SHAPES = ['body', 'boss', 'shaft', 'cutout', 'connector', 'keepout']
const LINKS = ['data sheet', 'drawing', 'manual', '3D model', 'shop page', 'pinout']
const BLOCKS = ['step', 'service', 'decision', 'person', 'store', 'part', 'output', 'input', 'state']
const TASK = ['id', 'who', 'group', 'team', 'title', 'goal', 'steps', 'result', 'links', 'folder', 'blocks', 'jobs', 'numbers', 'check']

const problems = []
const wrong = (where, what) => problems.push(`${where}: ${what}`)
const read = (name) => JSON.parse(readFileSync(new URL(name, DATA), 'utf8'))
const need = (where, object, fields) => { for (const f of fields) if (object[f] === undefined || object[f] === null || object[f] === '') wrong(where, `"${f}" is missing`) }
const oneOf = (where, what, value, list) => { if (!list.includes(value)) wrong(where, `${what} "${value}" is not one of: ${list.join(', ')}`) }
const isNumber = (x) => typeof x === 'number' && Number.isFinite(x)
const web = (where, url) => { if (url && !/^https?:\/\/\S+$/.test(url)) wrong(where, `"${url}" is not a web address`) }
/** A path in the repository. A file can have a heading after "#". */
function inRepo(where, path) {
  const [file, heading] = (path ?? '').split('#')
  if (!existsSync(new URL(file, REPO))) return wrong(where, `"${file}" is not in the repository`)
  if (heading && !headingsOf(file).includes(heading)) wrong(where, `${file} has no heading for "#${heading}"`)
}
/** The pages stay short: everything else belongs in docs/notes. */
const short = (where, text, most) => { if (text.length > most) wrong(where, `"${text}" has ${text.length} characters, at most ${most} fit`) }
const unique = (where, ids) => { const seen = new Set(); for (const id of ids) { if (seen.has(id)) wrong(where, `"${id}" is there twice`); seen.add(id) } return seen }

/** Points of a list: from `least` to `most` of them, each on one line. */
function points(where, what, list = [], least, most, long) {
  if (list.length < least || list.length > most) wrong(where, `"${what}" has ${list.length} points, not ${least} to ${most}`)
  for (const text of list) { need(where, { [what]: text }, [what]); short(where, text, long) }
}

/** The main sizes: [what, value, state]. All others are in the notes. */
function sizes(where, list = [], least, most) {
  if (list.length < least || list.length > most) wrong(where, `has ${list.length} main sizes, not ${least} to ${most}`)
  for (const [what, value, state] of list) {
    need(`${where}, size "${what}"`, { what, value }, ['what', 'value']); oneOf(`${where}, size "${what}"`, 'state', state, STATES)
    short(where, what, 24); short(where, value, 36)
  }
}

/** The website links to a heading in the notes, so the heading must be there, and only once. */
const headings = new Map()
function headingsOf(file) {
  if (!headings.has(file)) headings.set(file, [...readFileSync(new URL(file, REPO), 'utf8').matchAll(/^#{2,3} (.+)$/gm)].map((m) => anchor(m[1])))
  return headings.get(file)
}
function noted(where, name, title) {
  const times = headingsOf(`docs/notes/${name}.md`).filter((a) => a === anchor(title)).length
  if (times !== 1) wrong(where, `docs/notes/${name}.md has ${times} headings "${title}", not one`)
}

/** Every size that is written next to a drawing must agree with the drawing itself. */
function drawing(where, d) {
  need(where, d, ['title', 'shapes', 'state'])
  oneOf(where, 'state', d.state, STATES)
  if (!d.shapes.some((q) => q.k === 'body')) wrong(where, 'the outline of the body is missing')
  short(where, d.note ?? '', 90)
  for (const q of d.shapes) oneOf(where, 'shape', q.k, SHAPES)
  for (const q of d.holes ?? []) {
    if (!isNumber(q.x) || !isNumber(q.y) || !(q.d > 0 || (q.w > 0 && q.h > 0))) wrong(where, `bad hole ${JSON.stringify(q)}`)
    if (q.kind === 'threaded' && !q.thread) wrong(where, 'a threaded hole needs its thread')
  }
  for (const q of d.dims ?? []) {
    const written = Number(/[\d.]+/.exec(q.text)?.[0])
    const dx = q.a && Math.abs(q.a[0] - q.b[0]), dy = q.a && Math.abs(q.a[1] - q.b[1])
    const real = q.circle ? q.circle[2] : { top: dx, bottom: dx, left: dy, right: dy, along: Math.hypot(dx, dy) }[q.side]
    if (!(Math.abs(written - real) <= Math.max(0.11, written * 0.006))) wrong(where, `the size "${q.text}" is ${real} in the drawing`)
  }
}

function checkParts(project) {
  for (const id of project.parts) {
    const part = read(`parts/${id}.json`), where = `parts/${id}`
    need(where, part, ['id', 'name', 'short', 'count', 'on', 'versions']); noted(where, 'parts', part.name)
    if (part.versions.length > 1 && part.versions.filter((v) => v.assumed).length !== 1) wrong(where, 'several versions need one that is assumed')
    for (const v of part.versions) {
      const at = `${where}, ${v.id}`
      need(at, v, ['name']); sizes(at, v.key, 3, 8)
      for (const d of v.drawings) drawing(`${at}, ${d.title}`, d)
      for (const link of v.links) { need(at, link, ['title', 'url', 'opened']); oneOf(at, 'link', link.kind, LINKS); web(at, link.url) }
    }
  }
}

function checkRobots(project) {
  const jobs = new Set(), tasks = read('tasks.json').map((t) => t.id)
  for (const { file } of project.robots) {
    const robot = read(`robots/${file}.json`), where = `robots/${file}`
    need(where, robot, ['id', 'name', 'what', 'list', 'buy', 'jobs'])
    noted(where, file, 'To buy')
    for (const b of robot.buy) {
      need(`${where}, ${b.name}`, b, ['name', 'count']); short(where, b.name, 50); short(where, b.count, 24)
      if (b.task) oneOf(`${where}, ${b.name}`, 'task', b.task, tasks)
    }
    const own = unique(where, robot.jobs.map((j) => j.id)), lines = robot.list.flatMap((g) => g.items)
    const listed = unique(`${where}, list`, lines.flatMap((line) => line.jobs))
    for (const line of lines) short(`${where}, list`, line.name, 30)
    for (const id of own) if (!listed.has(id)) wrong(where, `the job "${id}" is in no line of the list`)
    for (const id of listed) if (!own.has(id)) wrong(where, `the list names the job "${id}", which does not exist`)
    for (const j of robot.jobs) {
      const at = `${where}, ${j.id}`
      jobs.add(`${robot.id}/${j.id}`)
      need(at, j, ['title']); noted(at, file, j.title)
      points(at, 'todo', j.todo, 1, 4, 52); points(at, 'pending', j.pending, 0, 2, 44); sizes(at, j.key, 0, 5)
    }
  }
  return jobs
}

function checkSupplies() {
  for (const group of read('supplies.json').groups) {
    for (const row of group.rows) {
      const at = `supplies, ${row.name}`
      need(at, row, ['name', 'sizes', 'count']); short(at, row.name, 40)
      for (const [size, url] of row.sizes) { need(at, { size }, ['size']); web(at, url) }
    }
  }
}

/** The area files are the source. The chart is made from them, so both must hold the same. */
function checkSoftware() {
  const { areas, roads } = read('software/areas.json'), done = read('software/done.json'), all = []
  const files = Object.keys(areas).map((id) => read(`software/${id}.json`))
  for (const file of files) {
    for (const b of file.blocks) {
      const at = `software, ${b.id}`
      all.push(b.id)
      need(at, b, ['title', 'line']); oneOf(at, 'kind', b.kind, BLOCKS); noted(at, `software/${file.area}`, b.title)
      points(at, 'todo', b.todo, done[b.id] ? 0 : 1, 4, 52); points(at, 'pending', b.pending, 0, 2, 44)
      if (!b.id.startsWith(`${file.area}.`)) wrong(at, `is in the file of "${file.area}"`)
      for (const tool of b.tools ?? []) { need(at, tool, ['name', 'repo']); web(at, tool.repo) }
    }
  }
  const blocks = unique('software', all)
  for (const file of files) for (const a of file.arrows) for (const id of [a.from, a.to]) if (!blocks.has(id)) wrong(`software, arrow ${a.from} to ${a.to}`, `there is no block "${id}"`)
  for (const [id, area] of Object.entries(areas)) {
    const at = `software/areas.json, ${id}`
    need(at, area, ['title', 'what', 'folder', 'stages']); short(at, area.what, 40); inRepo(at, area.folder)
    const placed = unique(at, area.stages.flatMap(([, names]) => names.map((name) => `${id}.${name}`)))
    for (const block of placed) if (!blocks.has(block)) wrong(at, `there is no block "${block}"`)
    for (const block of blocks) if (block.startsWith(`${id}.`) && !placed.has(block)) wrong(at, `the block "${block}" is in no stage`)
  }
  for (const r of roads) for (const end of [r.from, r.to]) if (end !== 'you' && !areas[end]) wrong('software/areas.json, roads', `there is no area "${end}"`)
  if (readFileSync(new URL('software/chart.json', DATA), 'utf8') !== write(chart())) wrong('software/chart.json', 'is not up to date. Run: node site/tools/chart.mjs')
  for (const [id, entry] of Object.entries(done)) { need(`software/done.json, ${id}`, entry, ['proof']); if (!blocks.has(id)) wrong('software/done.json', `there is no block "${id}"`) }
  return blocks
}

function checkTasks(project, jobs, blocks) {
  const tasks = read('tasks.json'), ids = unique('tasks', tasks.map((t) => t.id)), teams = project.teams.map((t) => t.id)
  unique('tasks, jobs', tasks.flatMap((t) => t.jobs))
  unique('tasks, blocks', tasks.flatMap((t) => t.blocks))
  for (const t of tasks) {
    const at = `task ${t.id}`
    need(at, t, TASK); oneOf(at, 'team', t.team, teams)
    if (!/^[A-Z][a-z]+( [A-Z]\.)?$/.test(t.who)) wrong(at, `"${t.who}": write only a first name and one initial`)
    short(at, t.title, 48); short(at, t.goal, 150); inRepo(at, t.folder)
    points(at, 'result', t.result, 1, 4, 90); points(at, 'check', t.check, 3, 5, 110); points(at, 'wait', t.wait, 0, 3, 130); points(at, 'skip', t.skip, 1, 4, 110)
    if (t.steps.length < 4 || t.steps.length > 7) wrong(at, `has ${t.steps.length} steps, not 4 to 7`)
    for (const [name, line, more] of t.steps) { short(at, name, 24); short(at, line, 90); points(`${at}, ${name}`, 'details', more, 2, 6, 120) }
    if (t.numbers.length < 3 || t.numbers.length > 24) wrong(at, `has ${t.numbers.length} numbers, not 3 to 24`)
    for (const [what, value] of t.numbers) { need(at, { what, value }, ['what', 'value']); short(at, what, 40); short(at, value, 110) }
    for (const id of t.jobs) if (!jobs.has(id)) wrong(at, `there is no job "${id}"`)
    for (const id of t.blocks) if (!blocks.has(id)) wrong(at, `there is no block "${id}"`)
    for (const link of t.links) { need(at, link, ['name']); web(at, link.url); if (!link.url) inRepo(at, link.path) }
  }
  const repo = (path) => existsSync(new URL(path, REPO)) && readFileSync(new URL(path, REPO), 'utf8')
  for (const [path, text] of taskPages()) if (repo(path) !== text) wrong(path, 'is not up to date. Run: node site/tools/task-pages.mjs')
  return ids
}

/** The site is public: no e-mail addresses. */
function checkPrivate() {
  for (const name of readdirSync(DATA, { recursive: true })) {
    if (!name.endsWith('.json')) continue
    const found = /[\w.+-]+@[\w.-]+\.(edu|com|org|net|io)\b/i.exec(readFileSync(new URL(name.replaceAll('\\', '/'), DATA), 'utf8'))
    if (found) wrong(name, `holds the e-mail address "${found[0]}"`)
  }
}

const project = read('project.json')
checkParts(project)
const jobs = checkRobots(project), blocks = checkSoftware(), tasks = checkTasks(project, jobs, blocks)
checkSupplies()
checkPrivate()
for (const p of problems.slice(0, 40)) console.error(p)
console.log(`${project.parts.length} parts, ${jobs.size} jobs, ${blocks.size} blocks, ${tasks.size} tasks: ${problems.length} problems`)
process.exitCode = problems.length ? 1 : 0
