// What all robots need: one short table. Each size links to its product.
import { h, out } from '../dom.js'
import { load, inRepo } from '../data.js'

export default async function suppliesPage({ hive }) {
  const { groups } = await load('supplies.json')
  return {
    node: h('div', { class: 'page' },
      h('header', { class: 'intro' }, h('h1', null, 'Supplies'),
        h('p', { class: 'lead' }, 'Stuff all the robots need. Click a size to see the product.'),
        out(inRepo(hive, 'hardware/supplies/order-list.csv'), 'Order list with part numbers')),
      h('div', { class: 'supplies' }, groups.map((g) => h('table', null, h('caption', null, g.title),
        h('thead', { class: 'hide' }, h('tr', null, ['Item', 'Size', 'How many'].map((t) => h('th', { scope: 'col' }, t)))),
        h('tbody', null, g.rows.map((r) => h('tr', null, h('th', { scope: 'row' }, r.name),
          h('td', null, r.sizes.map(([label, url]) => (url ? out(url, label) : h('span', null, label)))), h('td', null, r.count))))))))
  }
}
