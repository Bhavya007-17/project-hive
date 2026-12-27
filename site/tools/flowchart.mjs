// Draws the software flowchart as one picture, for the front page on GitHub: node site/tools/flowchart.mjs
// The website job runs it at every publish, so names and colors are always the newest.
import { readFileSync, writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'
import { connect, count } from '../js/data.js'
import { route } from '../js/route.js'

const SITE = new URL('../', import.meta.url)
const WIDE = 880, EDGE = 12, GAP = 78, DOWN = 40, PAD = 14           // a picture on GitHub is about 880 wide
const SQUARE = 12, STEP = 16, LINE = 17
const ROWS = [['you', 'app', 'key'], ['models', 'executive', 'composer'], ['perception', 'agent', 'onboard'], ['pages', 'network', 'safety'], ['drone', 'rover', 'mule', 'twin']]
const FONT = "-apple-system, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"    // the letters of GitHub's own pages

const css = readFileSync(new URL('css/base.css', SITE), 'utf8')
const color = (name) => css.match(new RegExp(`--${name}: (#[0-9a-f]+)`))[1]
const safe = (text) => text.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')

/** About how wide a text gets. A picture cannot measure its letters. */
const width = (text, size) => [...text].reduce((sum, c) => sum + (/[ .,'ijlftr/]/.test(c) ? .3 : /[mwMW]/.test(c) ? .82 : /[A-Z]/.test(c) ? .64 : .52), 0) * size

/** Breaks a text into lines that fit. */
function lines(text, size, room) {
  const all = ['']
  for (const word of text.split(' ')) {
    const longer = `${all.at(-1)} ${word}`.trim()
    if (all.at(-1) && width(longer, size) > room) all.push(word)
    else all[all.length - 1] = longer
  }
  return all
}

/** The folder a task writes its code in: "desktop/perception/map" counts as "desktop/perception". */
const folderOf = (task) => task.facts.find(([name]) => name === 'Code')?.[1].match(/\]\(([\w-]+(\/[\w-]+)?)/)?.[1]

/** The folders and the people of an area. A task that touches two areas brings its folder only to the first. */
export function placeOf(area, tasks) {
  const areaOf = (block) => block.split('.')[0], own = tasks.filter((t) => t.blocks.some((b) => areaOf(b) === area.id))
  return {
    folders: [...new Set([area.folder, ...own.filter((t) => areaOf(t.blocks[0]) === area.id).map(folderOf)].filter(Boolean))],
    names: [...new Set(own.map((t) => t.who).filter(Boolean))]
  }
}

/** What stands in one box, from top to bottom: [kind, text or state, x, y]. */
function fill(area, blocks, tasks, wide) {
  const room = wide - 2 * PAD, across = Math.floor((room + STEP - SQUARE) / STEP), out = [['title', area.title, 0, 14]]
  let y = 14
  for (const text of lines(area.what, 13, room)) out.push(['what', text, 0, y += LINE + 1])
  y += 10
  blocks.forEach((b, i) => out.push([b.state, '', (i % across) * STEP, y + Math.floor(i / across) * STEP]))
  y += Math.ceil(blocks.length / across) * STEP
  const { folders, names } = placeOf(area, tasks)
  for (const [kind, list] of [['folder', folders], ['who', names]]) if (list.length) for (const line of lines(list.map((x) => x.replaceAll(' ', '\u00a0')).join(', '), 13, room)) out.push([kind, line, 0, y += LINE])
  return { out, high: y + 5 + 2 * PAD }
}

export function picture(hive) {
  const boxes = new Map(), parts = []
  const text = (kind, x, y, words) => `<text class="${kind}" x="${Math.round(x)}" y="${Math.round(y)}">${safe(words)}</text>`
  let top = EDGE
  for (const row of ROWS) {
    const gap = row.length > 3 ? 14 : GAP, wide = (WIDE - 2 * EDGE - gap * (row.length - 1)) / row.length
    const cells = row.map((id) => { const area = hive.chart.areas.find((a) => a.id === id); return area && fill(area, [...hive.blocks.values()].filter((b) => b.area === id), hive.tasks, wide) })
    const high = Math.max(...cells.map((c) => c?.high ?? 0))
    row.forEach((id, i) => {
      const x = EDGE + i * (wide + gap), middle = top + high / 2
      if (id === 'you') {
        boxes.set(id, { x0: x + wide - 160, x1: x + wide, y0: middle - 24, y1: middle + 24 })
        parts.push(`<rect class="you" x="${x + wide - 160}" y="${middle - 24}" width="160" height="48" rx="8"/>`, text('title mid', x + wide - 80, middle + 5, 'You type one goal'))
      } else if (id === 'key') {
        Object.entries(count([...hive.blocks.values()].map((b) => b.state))).forEach(([state, n], k) => {
          const y = middle - 34 + k * 26
          parts.push(`<rect class="${state} key" x="${x + PAD}" y="${y}" width="16" height="16" rx="2"/>`, text('name', x + PAD + 26, y + 13, `${n} ${state}`))
        })
      } else {
        boxes.set(id, { x0: x, x1: x + wide, y0: top, y1: top + high })
        parts.push(`<rect class="area" x="${x}" y="${top}" width="${wide}" height="${high}" rx="8"/>`)
        for (const [kind, words, dx, dy] of cells[i].out) {
          parts.push(words ? text(kind, x + PAD + dx, top + PAD + dy, words) : `<rect class="${kind}" x="${x + PAD + dx}" y="${top + PAD + dy}" width="${SQUARE}" height="${SQUARE}" rx="2"/>`)
        }
      }
    })
    top += high + DOWN
  }
  const roads = hive.chart.roads.map((r) => {
    const points = route(boxes.get(r.from), boxes.get(r.to), r.way), [p, q] = points.length > 2 ? points.slice(1, 3) : points
    return `<path class="road" d="M${points.map((xy) => xy.map(Math.round).join(' ')).join('L')}" marker-end="url(#tip)"/>${r.text ? text('road mid', (p[0] + q[0]) / 2, (p[1] + q[1]) / 2 + 4, r.text) : ''}`
  })
  const tall = Math.round(top - DOWN + EDGE)
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${WIDE} ${tall}" width="${WIDE}" height="${tall}" role="img" aria-label="The software of Hive">
<style>
text { font: 13px ${FONT}; fill: ${color('ink')} } .mid { text-anchor: middle } .title { font-size: 16px; font-weight: 700 } .name { font-size: 14px } .what { fill: ${color('ash')} } .who { font-weight: 700 }
.area { fill: ${color('wash')} } .you { fill: none; stroke: ${color('ink')}; stroke-width: 2 } .done { fill: ${color('done')} } .assigned { fill: ${color('assigned')} } .left { fill: ${color('left')} }
path.road { fill: none; stroke: ${color('ink')}; stroke-width: 1.5 } text.road { paint-order: stroke; stroke: ${color('page')}; stroke-width: 6px; stroke-linejoin: round }
</style>
<defs><marker id="tip" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 5L0 10z" fill="${color('ink')}"/></marker></defs>
<rect width="${WIDE}" height="${tall}" rx="8" fill="${color('page')}"/>
${[...parts, ...roads].join('\n')}
</svg>
`
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const read = (name) => JSON.parse(readFileSync(new URL(`data/${name}`, SITE), 'utf8'))
  writeFileSync(new URL('flowchart.svg', SITE), picture(connect({ project: read('project.json'), tasks: read('tasks.json'), robots: [], chart: read('software/chart.json'), done: read('software/done.json'), status: read('status.json') })))
  console.log('site/flowchart.svg drawn')
}
