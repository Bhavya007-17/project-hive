// Loads the data files once and works out what is done, assigned and left. It always asks for the newest file, so a new update shows up right away.
const cache = new Map()

export function load(path) {
  if (!cache.has(path)) {
    cache.set(path, fetch(`data/${path}`, { cache: 'no-cache' }).then((r) => {
      if (!r.ok) throw new Error(`data/${path} answered ${r.status}`)
      return r.json()
    }).catch((error) => { cache.delete(path); throw error }))
  }
  return cache.get(path)
}

/** A task is done when its issue was closed as completed. */
export function taskState(task, status) {
  const issue = status.issues?.[task.id]
  if (issue?.state === 'closed' && issue.reason === 'completed') return 'done'
  return task.who ? 'assigned' : 'left'
}

/** The state of a thing that tasks cover: done when all its tasks are done, assigned as soon as somebody has one of them. */
export function stateOf(tasks, status) {
  const states = (tasks ?? []).map((t) => taskState(t, status))
  if (states.every((s) => s === 'left')) return 'left'
  return states.every((s) => s === 'done') ? 'done' : 'assigned'
}

/** Who has a task. A task that nobody has yet is open. */
export const nameOf = (t) => t.who || 'Open'

/** One task for each person: their first one. */
export const once = (tasks) => tasks.filter((t, i) => tasks.findIndex((x) => x.who === t.who) === i)

/** The headings and closing lines of a task page. The project lead is the one who speaks there. */
export function voice(t, tasks, lead) {
  const name = lead.split(' ')[0], first = once(tasks.filter((x) => x.lead && x.group === t.group && x.who !== t.who && x.who !== lead)).map((x) => x.who)
  if (!t.who) return { from: 'Nobody has this one yet.', result: 'What comes out of it', check: "It's done when", skip: 'Not part of this task', due: '', end: '', ask: 'Want this one? Tell me on Discord.' }
  if (t.who === lead) return { from: `${name} is doing this one.`, result: 'What comes out of it', check: "It's done when", skip: 'Not part of this task', due: 'Done by', end: '', ask: '' }
  return {
    from: `${name} assigned this to ${t.who}${t.who.endsWith('.') ? '' : '.'}`, result: 'What I need from you', check: "You're done when", skip: 'Not part of your task', due: 'Done by',
    end: 'All done? Tell me on Discord and I turn it green.', ask: `Stuck? Ask ${first.length ? `${first.join(' or ')} first, then me` : 'me'}, on Discord.`
  }
}

/** Splits a text into plain text, { code } and { name, to }. A bare web address is a link with its own address as name. */
export const pieces = (text) => String(text ?? '').split(/(`[^`]+`|\[[^\]]+\]\([^\s)]+\)|https?:\/\/[^\s<>]*[^\s<>.,;:!?)])/).filter(Boolean).map((part) => {
  const link = /^\[([^\]]+)\]\((#[^\s)]*|https?:\/\/[^\s)]+|[\w./#-]+)\)$/.exec(part)
  if (link) return { name: link[1], to: link[2] }
  if (/^`.+`$/.test(part)) return { code: part.slice(1, -1) }
  return /^https?:\/\//.test(part) ? { name: part.replace(/^https?:\/\/(www\.)?/, ''), to: part } : part
})

export function count(states) {
  const sum = { done: 0, assigned: 0, left: 0 }
  for (const state of states) sum[state] += 1
  return sum
}

/** Connect tasks with the jobs of the robots and the blocks of the chart. */
export function connect({ project, tasks, robots, buy = [], chart, done, status }) {
  const byId = new Map(tasks.map((t) => [t.id, t]))
  const collect = (key) => {
    const map = new Map()
    for (const t of tasks) for (const id of t[key]) map.set(id, [...(map.get(id) ?? []), t])
    return map
  }
  const jobTasks = collect('jobs'), blockTasks = collect('blocks')
  const jobs = new Map()
  for (const robot of robots) {
    for (const job of robot.jobs) {
      const id = `${robot.id}/${job.id}`, owners = jobTasks.get(id) ?? []
      jobs.set(id, { ...job, robot: robot.id, owners, state: stateOf(owners, status) })
    }
  }
  // One line of a robot's list covers a few jobs. It is assigned as soon as somebody works on one of them.
  const lists = new Map(robots.map((r) => [r.id, r.list.map((g) => ({ title: g.title, items: g.items.map((line) => {
    const own = line.jobs.map((id) => jobs.get(`${r.id}/${id}`))
    return { name: line.name, jobs: own, state: own.every((j) => j.state === 'done') ? 'done' : own.some((j) => j.state !== 'left') ? 'assigned' : 'left' }
  }) }))]))
  const inWork = new Set(chart.areas.filter((a) => a.in_work).map((a) => a.id))
  const blocks = new Map(chart.blocks.map((b) => {
    const owners = blockTasks.get(b.id) ?? [], area = b.id.split('.')[0], now = !done[b.id] && !owners.length && inWork.has(area)
    return [b.id, { ...b, area, owners, now, state: done[b.id] ? 'done' : now ? 'assigned' : stateOf(owners, status) }]
  }))
  return { project, tasks, byId, robots, buy, lists, jobs, blocks, chart, status, stateOfTask: (t) => taskState(t, status) }
}

export async function loadAll() {
  const project = await load('project.json')
  const [tasks, buy, robots, chart, done, status] = await Promise.all([
    load('tasks.json'), load('buy.json'),
    Promise.all(project.robots.map((r) => load(`robots/${r.file}.json`))),
    load('software/chart.json'), load('software/done.json'), load('status.json')
  ])
  return connect({ project, tasks, robots, buy, chart, done, status })
}

/** Who works on some blocks, each name once. */
export const namesOf = (blocks) => [...new Set(blocks.flatMap((b) => b.owners.map((t) => t.who)).filter(Boolean))]

/** Where a link leads: a page of this site ("#drone"), another site, or a file or folder in the repository. A file can have a heading after "#". */
export const address = (to, repository) => (/^(#|https?:)/.test(to) ? to : `${repository}/${/\.[a-z0-9]+(#|$)/i.test(to) ? 'blob' : 'tree'}/main/${to}`)

/** The address that GitHub gives to a heading: small letters, no signs, dashes for spaces. */
export const anchor = (title) => title.toLowerCase().replace(/[^\p{L}\p{M}\p{N}\p{Pc}\- ]/gu, '').replaceAll(' ', '-')

/** One section of a Markdown text, without its heading. An empty address means the whole text. */
export function sectionOf(text, id) {
  const lines = text.split(/\r?\n/)
  if (!id) return lines.join('\n').trim()
  let level = 0, code = false
  const section = []
  for (const line of lines) {
    if (line.startsWith('```')) code = !code
    const heading = !code && /^(#+) (.+)$/.exec(line)
    if (level && heading && heading[1].length <= level) break
    if (level) section.push(line)
    else if (heading && anchor(heading[2].trim()) === id) level = heading[1].length
  }
  return section.join('\n').trim()
}
