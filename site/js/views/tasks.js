// Everybody's tasks: one card for each person, and one page for each task with everything they need.
import { h, rich, link, mark, day, sizes, bullets, facts } from '../dom.js'
import { nameOf, once, voice } from '../data.js'
import { openLine, buyFacts } from './robot.js'

/** The steps that somebody ticked. They stay in the browser of that person, nobody else sees them. */
const KEY = 'hive-steps'
function ticked(id) {
  try { return JSON.parse(localStorage.getItem(KEY))?.[id] ?? [] } catch { return [] }
}
function tick(id, name, yes) {
  try {
    const all = JSON.parse(localStorage.getItem(KEY)) ?? {}
    localStorage.setItem(KEY, JSON.stringify({ ...all, [id]: [...ticked(id).filter((x) => x !== name), ...(yes ? [name] : [])] }))
  } catch (error) { console.error(error) }                            // a browser that keeps nothing still shows the page
}
const isDone = (hive, t, name) => hive.stateOfTask(t) === 'done' || ticked(t.id).includes(name)
const tasksOf = (hive, who) => hive.tasks.filter((t) => t.who === who)

const card = (hive, who) => h('section', { class: 'card' }, h('h3', null, nameOf({ who })),
  tasksOf(hive, who).map((t) => h('a', { href: `#tasks/${t.id}` },
    h('h4', null, t.title, mark(hive.stateOfTask(t))),
    h('ul', { class: 'ticks' }, t.steps.map(([name]) => { const yes = isDone(hive, t, name); return h('li', { class: yes && 'yes' }, name, yes && h('span', { class: 'hide' }, ', done')) })))))

function board(hive) {
  const p = hive.project
  return h('div', { class: 'page' },
    h('header', { class: 'intro' }, h('h1', null, 'Tasks'),
      h('p', { class: 'lead' }, `I've got a task for everyone. Open yours, follow the steps and have it done by ${day(p.due)}. Most take about ${p.hours} hours, and all you need is a laptop.`),
      h('p', null, `${p.lead.split(' ')[0]}, team lead`)),
    p.teams.map((team) => h('section', { class: 'team' }, h('h2', null, team.title),
      h('div', { class: 'cards' }, once(hive.tasks).filter((t) => t.team === team.id).map((t) => card(hive, t.who))))))
}

const part = (title, ...children) => h('section', null, h('h2', null, title), children)
const points = (title, rows) => rows?.length > 0 && part(title, bullets(rows))

/** One step with its box. A step that finds a part shows the same facts as "To buy" on the robot's page. */
function step(hive, t, [name, line, more = [], item]) {
  const box = h('input', { type: 'checkbox', checked: isDone(hive, t, name), disabled: hive.stateOfTask(t) === 'done', onchange: () => tick(t.id, name, box.checked) })
  return h('li', null, h('label', null, box, h('strong', null, name)), line && h('p', null, rich(line)), more.length > 0 && bullets(more), item && buyFacts(hive.buy.find((b) => b.id === item), true))
}

/** The jobs of a robot that this task covers. Each one opens its sizes and holes. */
function ownLines(hive, t) {
  const own = [...hive.lists.values()].flat().map((g) => ({ title: g.title, lines: g.items.filter((line) => line.jobs.some((j) => j.owners.includes(t))) })).filter((g) => g.lines.length)
  return own.length > 0 && part('Sizes for each part', own.map((g) => [h('h3', null, g.title), h('ul', { class: 'pills' }, g.lines.map((line) => h('li', null, h('button', { type: 'button', onclick: () => openLine(hive, line) }, line.name))))]))
}

function taskPage(hive, t) {
  const all = tasksOf(hive, t.who), say = voice(t, hive.tasks, hive.project.lead)
  return h('article', { class: 'page task' },
    h('a', { class: 'back', href: '#tasks' }, 'All tasks'),
    h('p', { class: 'person' }, h('strong', null, nameOf(t)), mark(hive.stateOfTask(t), true)),
    all.length > 1 && h('nav', { class: 'own', 'aria-label': t.who ? `Tasks of ${t.who}` : 'Open tasks' }, all.map((x) => h('a', { href: `#tasks/${x.id}`, 'aria-current': x === t && 'page' }, x.title))),
    h('h1', null, t.title),
    h('p', { class: 'lead' }, t.goal),
    h('div', { class: 'split' },
      h('div', { class: 'work' },
        facts(say.due ? [...t.facts, [say.due, day(hive.project.due)]] : t.facts),
        part('Steps', h('ol', { class: 'steps' }, t.steps.map((x) => step(hive, t, x))), say.end && h('p', { class: 'end' }, say.end)),
        points(say.check, t.check),
        points('Working with the others', t.wait),
        points(say.skip, t.skip)),
      h('aside', null,
        points(say.result, t.result),
        t.links.length > 0 && part('Links', h('ul', null, t.links.map(([name, to]) => h('li', null, link(to, name))))),
        say.ask && h('p', null, say.ask))),
    t.numbers.length > 0 && h('details', { class: 'more' }, h('summary', null, 'Numbers'), sizes(t.numbers)),
    ownLines(hive, t))
}

export default async function tasksPage({ hive }) {
  const node = h('div')
  return {
    node,
    go(entry, first) {
      const task = hive.byId.get(entry)
      node.replaceChildren(task ? taskPage(hive, task) : board(hive))
      if (!first) scrollTo(0, 0)
    }
  }
}
