// The software in three steps: all areas on one screen, then the flowchart of one area, then one block.
import { h, s, rich, link, mark, legend, day, listed } from '../dom.js'
import { load, count, nameOf, namesOf } from '../data.js'
import { note } from '../notes.js'
import { route } from '../route.js'

/** Which areas somebody builds at this moment. Before the start date the other tasks only wait for it. */
export function nowText(hive, today = new Date()) {
  const busy = hive.chart.areas.filter((a) => [...hive.blocks.values()].some((b) => b.now && b.area === a.id)).map((a) => a.title)
  const later = today < new Date(`${hive.project.start}T00:00`) && `Everything ${busy.length ? 'else that\'s ' : ''}orange kicks off ${day(hive.project.start)}.`
  return [busy.length > 0 && `Working on it now: ${new Intl.ListFormat('en').format(busy)}. `, later].filter(Boolean).join('')
}

/** One small square for each block, so that a whole area is seen at a glance. */
const squares = (blocks) => h('span', { class: 'squares', 'aria-hidden': 'true' }, blocks.map((b) => h('i', { class: b.state, title: b.title })))

/** Who works on it. A name never breaks inside. */
const people = (blocks) => { const names = namesOf(blocks); return names.length > 0 && h('strong', null, names.map((name) => name.replaceAll(' ', '\u00a0')).join(', ')) }

const states = (blocks) => count(blocks.map((b) => b.state))
const BODIES = ['drone', 'rover', 'mule', 'twin']                    // the bottom row of the overview
const FLOW = ['main', 'yes', 'no', 'loop', 'stop']                   // arrows of the flow; the others only carry data

/** All areas with the arrows between them. The arrows follow the boxes when the window changes. */
function whole(hive, own) {
  const cells = new Map([['you', h('p', { class: 'you' }, 'You type one goal')], ...hive.chart.areas.map((a) => [a.id,
    h('a', { class: 'area', style: BODIES.includes(a.id) ? null : `grid-area:${a.id}`, href: `#software/${a.id}` }, h('h2', null, a.title), h('p', null, a.what), own.get(a.id).some((b) => b.now) && h('strong', null, 'Working on it now'), squares(own.get(a.id)), people(own.get(a.id)))])])
  const lines = s('svg', { class: 'roads', 'aria-hidden': 'true' })
  const grid = h('div', { class: 'system' }, lines, [...cells].filter(([id]) => !BODIES.includes(id)).map(([, cell]) => cell), h('div', { class: 'bodies' }, BODIES.map((id) => cells.get(id))))
  const draw = () => {
    const from = grid.getBoundingClientRect()
    const box = (id) => { const r = cells.get(id).getBoundingClientRect(); return { x0: r.left - from.left, x1: r.right - from.left, y0: r.top - from.top, y1: r.bottom - from.top } }
    lines.replaceChildren(s('defs', null, s('marker', { id: 'tip', viewBox: '0 0 10 10', refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, markerUnits: 'userSpaceOnUse', orient: 'auto' }, s('path', { d: 'M0 0L10 5L0 10z' }))),
      ...hive.chart.roads.map((r) => {
        const points = route(box(r.from), box(r.to), r.way), [p, q] = points.length > 2 ? points.slice(1, 3) : points
        return s('g', null, s('path', { d: `M${points.map((xy) => xy.map(Math.round).join(' ')).join('L')}`, 'marker-end': 'url(#tip)' }), r.text && s('text', { x: (p[0] + q[0]) / 2, y: (p[1] + q[1]) / 2 }, r.text))
      }))
  }
  const watch = new ResizeObserver(draw)
  watch.observe(grid)
  return {
    close: () => watch.disconnect(),
    node: h('div', { class: 'page' },
      h('header', { class: 'title' }, h('div', null, h('h1', null, 'Software'), h('p', { class: 'lead' }, 'Each square is one piece of the software. Click an area to look inside.'), h('p', { class: 'now' }, nowText(hive))), legend(states([...hive.blocks.values()]))),
      grid, allCode(hive))
  }
}

/** Every open-source project we build on. The list is long, so it loads when somebody opens it. */
function allCode(hive) {
  const list = h('ul', { class: 'shop' })
  const fill = async () => {
    if (list.childElementCount) return
    const files = await Promise.all(hive.chart.areas.map((a) => load(`software/${a.id}.json`)))
    const repos = new Map(files.flatMap((f) => f.blocks.flatMap((b) => b.tools ?? [])).filter((t) => t.repo).map((t) => {
      const github = t.repo.match(/^https:\/\/github\.com\/([^/]+\/[^/]+)/)
      return github ? [github[1], github[0]] : [t.repo.replace(/^https?:\/\/(www\.)?/, ''), t.repo]
    }))
    list.replaceChildren(...[...repos].sort(([a], [b]) => a.localeCompare(b)).map(([name, url]) => h('li', null, link(url, name))))
  }
  return h('details', { class: 'more', ontoggle: fill }, h('summary', null, 'All open-source code we use'), list)
}

/** What is left to do for one block, what is pending, the code it uses and its neighbors. */
function blockCard(hive, area, b, data) {
  if (!b) return [h('p', null, "Click a box to see what's left to do."), h('p', null, link(area.folder, 'Folder on GitHub'))]
  const code = data.tools ?? [], row = (t) => h('li', null, link(t.repo, t.name)), short = code.length > 5 ? 4 : 5
  const near = (title, ids) => ids.length > 0 && h('details', null, h('summary', null, title), h('ul', null, [...new Set(ids)].map((id) => h('li', null, h('a', { href: `#software/${id}` }, hive.blocks.get(id).title)))))
  return [
    h('h2', null, b.title),
    h('p', { class: 'person' }, mark(b.state, true), b.owners.map((t) => h('a', { href: `#tasks/${t.id}` }, nameOf(t))), b.now && 'Working on it now'),
    h('p', null, rich(b.line)),
    b.state !== 'done' && [listed('To do', data.todo), listed('Pending', data.pending)],
    code.length > 0 && h('div', null, h('h3', null, 'Code we use'), h('ul', null, code.slice(0, short).map(row)),
      code.length > short && h('details', null, h('summary', null, `${code.length - short} more`), h('ul', null, code.slice(short).map(row)))),
    near('Gets from', hive.chart.links.filter((l) => l[1] === b.id).map((l) => l[0])),
    near('Gives to', hive.chart.links.filter((l) => l[0] === b.id).map((l) => l[1])),
    h('p', { class: 'after' }, note(`software/${area.id}`, b.title, 'How it works, all the details'))
  ].flat(3).filter(Boolean)
}

/** The flowchart of one area: its stages as columns, read from top to bottom. The boxes carry only a name. */
async function oneArea(hive, area) {
  const data = await load(`software/${area.id}.json`), all = hive.chart.areas, next = all[(all.indexOf(area) + 1) % all.length]
  const flows = new Set(data.arrows.filter((a) => FLOW.includes(a.kind)).map((a) => `${a.from} ${a.to}`)), boxes = new Map()
  const stage = ([title, names]) => h('section', null, h('h2', null, title), h('ul', null, names.map((name, i) => {
    const b = hive.blocks.get(`${area.id}.${name}`), a = h('a', { class: `box ${b.state} ${b.kind}`, href: `#software/${b.id}` }, b.title, people([b]))
    boxes.set(b.id, a)
    return h('li', { class: flows.has(`${b.id} ${area.id}.${names[i + 1]}`) && 'next' }, a)
  })))
  const side = h('aside', { class: 'about', 'aria-live': 'polite' }), flow = h('div', { class: `stages${area.flow ? ' flow' : ''}`, style: `--columns:${area.stages.length}` }, area.stages.map(stage))
  return {
    node: h('div', { class: 'page' },
      h('a', { class: 'back', href: '#software' }, 'Whole system'),
      h('header', { class: 'title' }, h('div', null, h('h1', null, area.title), h('p', { class: 'lead' }, area.what)), legend(states([...boxes.keys()].map((id) => hive.blocks.get(id))))),
      h('div', { class: 'beside' }, flow, side),
      h('p', { class: 'next-area' }, 'Next: ', h('a', { href: `#software/${next.id}` }, next.title))),
    pick(id) {
      const near = new Set(hive.chart.links.filter((l) => l.includes(id)).flat())
      flow.classList.toggle('picked', id !== null)
      for (const [key, box] of boxes) {
        box.classList.toggle('near', near.has(key))
        if (key === id) box.setAttribute('aria-current', 'true'); else box.removeAttribute('aria-current')
      }
      side.replaceChildren(...blockCard(hive, area, hive.blocks.get(id), data.blocks.find((b) => b.id === id)))
      if (id && side.getBoundingClientRect().top > innerHeight - 120) side.scrollIntoView({ block: 'nearest' })
    }
  }
}

export default async function softwarePage({ hive }) {
  const node = h('div'), own = new Map(hive.chart.areas.map((a) => [a.id, [...hive.blocks.values()].filter((b) => b.area === a.id)]))
  let page = null, shown
  return {
    node,
    async go(entry, first) {
      const area = hive.chart.areas.find((a) => a.id === entry?.split('.')[0]) ?? null
      if (area !== shown) {
        const built = area ? await oneArea(hive, area) : whole(hive, own)
        page?.close?.()
        page = built; shown = area
        node.replaceChildren(page.node)
        if (!first) scrollTo(0, 0)
      }
      page.pick?.(hive.blocks.has(entry) ? entry : null)
    },
    close: () => page?.close?.()
  }
}
