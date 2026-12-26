// One robot: what is left to do, the parts we have and what to buy. The points of a line open in a sheet.
import { h, mark, share, legend, out, sheet, sizes, bullets, listed } from '../dom.js'
import { load, count, notes, once } from '../data.js'
import { drawing } from '../drawing.js'

const person = (t) => h('a', { href: `#tasks/${t.id}` }, t.who)
const people = (tasks) => h('p', { class: 'people' }, once(tasks).map(person))

/** One line of the list: what to do and what is pending. The sizes stay folded. */
export function openLine(hive, line) {
  const { jobs } = line, owners = [...new Set(jobs.flatMap((j) => j.owners))], sized = jobs.filter((j) => j.key), one = jobs.length === 1
  sheet(line.name, owners.length > 0 && people(owners),
    h('h3', null, 'To do'),
    jobs.map((j) => [!one && h('h4', null, mark(j.state), ' ', j.title), bullets(j.todo)]),
    listed('Pending', [...new Set(jobs.flatMap((j) => j.pending ?? []))]),
    h('details', { class: 'more' }, h('summary', null, sized.length ? 'Sizes' : 'Details'), sized.map((j) => sizes(j.key, !one && j.title)),
      h('p', null, 'Where every number comes from: ', jobs.map((j, i) => [i > 0 && ', ', out(notes(hive, j.robot, j.title), one ? 'notes on GitHub' : j.title)]))))
}

/** The holes and data sheets of a part. If we do not know the model yet, the reader chooses it. */
function openPart(hive, part) {
  const body = h('div'), start = Math.max(0, part.versions.findIndex((v) => v.assumed))
  const show = (v) => body.replaceChildren(
    h('ul', { class: 'row' }, v.links.map((l) => h('li', null, out(l.url, l.title)))),
    h('div', { class: 'drawings' }, v.drawings.map(drawing)), sizes(v.key),
    h('p', { class: 'after' }, out(notes(hive, 'parts', part.name), 'Every number and warning')))
  show(part.versions[start])
  sheet(part.name, part.versions.length > 1 && h('fieldset', { class: 'models' }, h('legend', null, 'Which one is it? Check the label on the part.'), part.versions.map((v, i) =>
    h('label', null, h('input', { type: 'radio', name: 'model', checked: i === start, onchange: () => show(v) }), v.name))), body)
}

export default async function robotPage({ hive, tab }) {
  const { file } = hive.project.robots.find((r) => r.id === tab), robot = hive.robots.find((r) => r.id === file), list = hive.lists.get(robot.id)
  const parts = (await Promise.all(hive.project.parts.map((id) => load(`parts/${id}.json`)))).filter((p) => p.on.some((o) => o.robot === robot.id))
  const teams = hive.project.teams.filter((t) => t.tab === tab), crew = hive.tasks.filter((t) => teams.some((team) => team.id === t.team))
  const counts = count(list.flatMap((g) => g.items.map((line) => line.state)))
  const node = h('div', { class: 'page robot' },
    h('header', { class: 'title' }, h('div', null, h('h1', null, robot.name), h('p', { class: 'lead' }, robot.what), crew.length > 0 && people(crew)), legend(counts)),
    share(counts, robot.name),
    h('div', { class: 'todo' }, list.map((g) => h('section', null, h('h2', null, g.title), h('ul', null, g.items.map((line) =>
      h('li', null, h('button', { type: 'button', onclick: () => openLine(hive, line) }, mark(line.state), line.name))))))),
    parts.length > 0 && h('section', null, h('h2', null, 'Parts we have'),
      h('div', { class: 'have' }, parts.map((p) => h('button', { type: 'button', onclick: () => openPart(hive, p) },
        h('strong', null, p.short), h('small', null, `${p.on.find((o) => o.robot === robot.id).count} on this robot`), h('u', null, 'Holes and data sheet'))))),
    h('section', null, h('h2', null, 'To buy'),
      h('ul', { class: 'shop' }, robot.buy.map((b) => h('li', null, h('strong', null, b.name), h('span', null, b.count), b.task && h('small', null, person(hive.byId.get(b.task)), ' finds the exact one'))))))
  return {
    node,
    go(entry) {
      const part = parts.find((p) => entry === `part-${p.id}`)
      if (part) openPart(hive, part)
    }
  }
}
