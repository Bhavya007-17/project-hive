// One robot: what is left to do, the parts we have and what to buy. Every line opens in a sheet.
import { h, mark, share, legend, link, sheet, sizes, bullets, listed, facts } from '../dom.js'
import { load, count, nameOf, once } from '../data.js'
import { note } from '../notes.js'
import { drawing } from '../drawing.js'

const person = (t) => h('a', { href: `#tasks/${t.id}` }, nameOf(t))
const people = (tasks) => h('p', { class: 'people' }, once(tasks).map(person))

/** One line of the list: what to do and what is pending. The sizes stay folded. */
export function openLine(hive, line) {
  const { jobs } = line, owners = [...new Set(jobs.flatMap((j) => j.owners))], sized = jobs.filter((j) => j.key?.length), one = jobs.length === 1
  sheet(line.name, owners.length > 0 && people(owners),
    h('h3', null, 'To do'),
    jobs.map((j) => [!one && h('h4', null, mark(j.state), ' ', j.title), bullets(j.todo)]),
    listed('Pending', [...new Set(jobs.flatMap((j) => j.pending ?? []))]),
    h('details', { class: 'more' }, h('summary', null, sized.length ? 'Sizes' : 'More'), sized.map((j) => sizes(j.key, !one && j.title)),
      h('p', null, 'Long notes'), h('ul', { class: 'row' }, jobs.map((j) => h('li', null, note(j.robot, j.title))))))
}

/** The holes and data sheets of a part. If we do not know the model yet, the reader chooses it. */
function openPart(part) {
  const body = h('div'), start = Math.max(0, part.versions.findIndex((v) => v.assumed))
  const show = (v) => body.replaceChildren(
    h('ul', { class: 'row' }, v.links.map((l) => h('li', null, link(l.url, l.title)))),
    h('div', { class: 'drawings' }, v.drawings.map(drawing)), sizes(v.key),
    h('p', { class: 'after' }, note('parts', part.name, 'Long notes')))
  show(part.versions[start])
  sheet(part.name, part.versions.length > 1 && h('fieldset', { class: 'models' }, h('legend', null, 'Which one is it? Check the label on the part.'), part.versions.map((v, i) =>
    h('label', null, h('input', { type: 'radio', name: 'model', checked: i === start, onchange: () => show(v) }), v.name))), body)
}

/** What a part is for and what to look for. The page of the task that finds it shows the same. */
const need = (on) => Object.entries(on).map(([robot, n], _, all) => (all.length > 1 ? `${n} for the ${robot}` : n)).join(', ')
export const buyFacts = (b, folded) => [facts([...(folded ? [['Part', b.name]] : []), ...b.facts, ['Need', need(b.on)]]), folded
  ? h('details', null, h('summary', null, 'What to look for'), bullets(b.look))
  : [h('h3', null, 'What to look for'), bullets(b.look)]]

function openBuy(hive, b, robot) {
  const task = b.task && hive.byId.get(b.task)
  sheet(b.name, buyFacts({ ...b, on: { [robot]: b.on[robot] } }), task && h('p', { class: 'after' }, person(task), ' finds the exact one.'))
}

export default async function robotPage({ hive, tab }) {
  const { file } = hive.project.robots.find((r) => r.id === tab), robot = hive.robots.find((r) => r.id === file), list = hive.lists.get(robot.id)
  const parts = (await Promise.all(hive.project.parts.map((id) => load(`parts/${id}.json`)))).filter((p) => p.on.some((o) => o.robot === robot.id))
  const buy = hive.buy.filter((b) => b.on[robot.id]), teams = hive.project.teams.filter((t) => t.tab === tab), crew = hive.tasks.filter((t) => teams.some((team) => team.id === t.team))
  const counts = count(list.flatMap((g) => g.items.map((line) => line.state)))
  const node = h('div', { class: 'page robot' },
    h('header', { class: 'top' }, h('h1', null, robot.name), h('p', { class: 'lead' }, robot.what), crew.length > 0 && people(crew), share(counts, robot.name), legend(counts)),
    h('section', null, h('h2', null, 'To do'), h('div', { class: 'todo' }, list.map((g) => h('section', null, h('h3', null, g.title), h('ul', null, g.items.map((line) =>
      h('li', null, h('button', { type: 'button', onclick: () => openLine(hive, line) }, mark(line.state), line.name)))))))),
    parts.length > 0 && h('section', { 'data-parts': true, tabindex: -1 }, h('h2', null, 'Parts we have'),
      h('div', { class: 'have' }, parts.map((p) => h('button', { type: 'button', onclick: () => openPart(p) },
        h('strong', null, p.short), h('small', null, `${p.on.find((o) => o.robot === robot.id).count} on this robot`), h('u', null, 'Holes and data sheet'))))),
    h('section', null, h('h2', null, 'To buy'),
      h('div', { class: 'have' }, buy.map((b) => h('button', { type: 'button', onclick: () => openBuy(hive, b, robot.id) },
        h('strong', null, b.name), h('small', null, `Need ${b.on[robot.id]}`), h('u', null, 'What it is for'))))))
  return {
    node,
    go(entry) {
      if (entry === 'parts') node.querySelector('[data-parts]')?.scrollIntoView()
      const part = parts.find((p) => entry === `part-${p.id}`), item = buy.find((b) => entry === `buy-${b.id}`)
      if (part) openPart(part)
      if (item) openBuy(hive, item, robot.id)
    }
  }
}
