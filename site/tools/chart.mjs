// Collects the names and arrows of all blocks in site/data/software/chart.json, so that the site opens fast.
// Run it after you add, remove, rename or connect a block: node site/tools/chart.mjs
import { readFileSync, writeFileSync } from 'node:fs'

const FOLDER = new URL('../data/software/', import.meta.url)
const read = (name) => JSON.parse(readFileSync(new URL(name, FOLDER), 'utf8'))

export function chart() {
  const plan = read('areas.json'), files = Object.keys(plan.areas).map((id) => read(`${id}.json`))
  return {
    areas: Object.entries(plan.areas).map(([id, area]) => ({ id, ...area })),
    roads: plan.roads,
    blocks: files.flatMap((f) => f.blocks.map(({ id, kind, title, line }) => ({ id, kind, title, line }))),
    links: files.flatMap((f) => f.arrows.map((a) => [a.from, a.to]))
  }
}

/** One row for each entry, so that a change stays readable in a pull request. */
export const write = (data) => `{\n${Object.entries(data).map(([key, rows]) => `  "${key}": [\n${rows.map((r) => `    ${JSON.stringify(r)}`).join(',\n')}\n  ]`).join(',\n')}\n}\n`

if (process.argv[1]?.endsWith('chart.mjs')) {
  const data = chart()
  writeFileSync(new URL('chart.json', FOLDER), write(data))
  console.log(`${data.blocks.length} blocks in ${data.areas.length} areas, ${data.links.length} arrows`)
}
