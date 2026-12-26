// Everybody's tasks: one card for each person, and one page for each task with everything they need.
import { h, rich, out, mark, day, sizes, bullets } from '../dom.js'
import { inRepo, once, voice } from '../data.js'
import { openLine } from './robot.js'

/** Which steps are ticked in the issue on GitHub. */
const ticks = (hive, t) => (hive.stateOfTask(t) === 'done' ? t.steps.map(() => true) : hive.status.issues?.[t.id]?.ticks ?? [])
const done = (yes) => yes && h('span', { class: 'hide' }, ', done')
const tasksOf = (hive, who) => hive.tasks.filter((t) => t.who === who)

const card = (hive, who) => h('section', { class: 'card' }, h('h3', null, who),
  tasksOf(hive, who).map((t, _, all, ticked = ticks(hive, t)) => h('a', { href: `#tasks/${t.id}` },
    h('h4', null, t.title, mark(hive.stateOfTask(t))),
    h('ul', { class: 'ticks' }, t.steps.map(([name], i) => h('li', { class: ticked[i] && 'yes' }, name, done(ticked[i])))))))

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

/** The jobs of a robot that this task covers. Each one opens its sizes and holes. */
function ownLines(hive, t) {
  const own = [...hive.lists.values()].flat().map((g) => ({ title: g.title, lines: g.items.filter((line) => line.jobs.some((j) => j.owners.includes(t))) })).filter((g) => g.lines.length)
  return own.length > 0 && part('Sizes for each part', own.map((g) => [h('h3', null, g.title), h('ul', { class: 'pills' }, g.lines.map((line) => h('li', null, h('button', { type: 'button', onclick: () => openLine(hive, line) }, line.name))))]))
}

function taskPage(hive, t) {
  const ticked = ticks(hive, t), issue = hive.status.issues?.[t.id], all = tasksOf(hive, t.who), say = voice(t, hive.tasks, hive.project.lead)
  return h('article', { class: 'page task' },
    h('a', { class: 'back', href: '#tasks' }, 'All tasks'),
    h('p', { class: 'person' }, h('strong', null, t.who), mark(hive.stateOfTask(t), true)),
    all.length > 1 && h('nav', { class: 'own', 'aria-label': `Tasks of ${t.who}` }, all.map((x) => h('a', { href: `#tasks/${x.id}`, 'aria-current': x === t && 'page' }, x.title))),
    h('h1', null, t.title),
    h('p', { class: 'lead' }, t.goal),
    h('div', { class: 'split' },
      h('ol', { class: 'steps' }, t.steps.map(([name, line, more], i) => h('li', { class: ticked[i] && 'yes' }, h('strong', null, name, done(ticked[i])), h('span', null, rich(line)), bullets(more)))),
      h('aside', null,
        part(say.result, bullets(t.result)),
        part('Links', h('ul', null,
          issue && h('li', null, out(issue.url, 'Check off your steps on GitHub')),
          h('li', null, out(inRepo(hive, t.folder), 'Where your files go')),
          t.links.map((x) => h('li', null, out(x.url ?? inRepo(hive, x.path), x.name))),
          h('li', null, out(inRepo(hive, 'docs/setup.md'), 'Setup guide')),
          h('li', null, out(inRepo(hive, 'CONTRIBUTING.md'), 'How to get your stuff on GitHub')))),
        h('p', { class: 'due' }, `${say.due} ${day(hive.project.due)}`), say.ask && h('p', null, say.ask)),
      h('div', { class: 'parts' },
        part('Numbers', sizes(t.numbers)),
        ownLines(hive, t),
        points(say.check, t.check),
        points('Working with the others', t.wait),
        points(say.skip, t.skip))))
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
