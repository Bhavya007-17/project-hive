// How to set up a laptop: one section for each tool. Every task links to the ones it needs.
import { h, rich, facts } from '../dom.js'
import { load } from '../data.js'

/** A step is a line of text. { code } to copy belongs to the step before it. */
function steps(rows) {
  const list = h('ol', { class: 'numbered' })
  for (const x of rows) x.code ? list.lastChild.append(h('pre', null, h('code', null, x.code))) : list.append(h('li', null, rich(x)))
  return list
}

export default async function setupPage() {
  const all = await load('setup.json')
  const sections = new Map(all.map((x) => [x.id, h('section', { tabindex: -1 }, h('h2', null, x.title), facts([['For', x.for]]), steps(x.steps), x.check && facts([['Works when', x.check]]))]))
  return {
    node: h('div', { class: 'page setup' },
      h('header', { class: 'intro' }, h('h1', null, 'Setup'), h('p', { class: 'lead' }, 'Your task says which of these you need.'),
        h('ul', { class: 'row' }, all.map((x) => h('li', null, h('a', { href: `#setup/${x.id}` }, x.title))))),
      [...sections.values()]),
    go: (entry) => sections.get(entry)?.scrollIntoView()
  }
}
