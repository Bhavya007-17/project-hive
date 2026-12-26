// Small helpers to build the page. Text always goes in as text, never as HTML.
const SVG = 'http://www.w3.org/2000/svg'

function fill(node, props, children) {
  for (const [key, value] of Object.entries(props ?? {})) {
    if (value === null || value === undefined || value === false) continue
    if (key.startsWith('on')) node.addEventListener(key.slice(2), value)
    else if (key === 'value' || key === 'checked' || key === 'open') node[key] = value
    else node.setAttribute(key, value === true ? '' : value)
  }
  node.append(...children.flat(9).filter((c) => c !== null && c !== undefined && c !== false))
  return node
}
export const h = (tag, props, ...children) => fill(document.createElement(tag), props, children)
export const s = (tag, props, ...children) => fill(document.createElementNS(SVG, tag), props, children)

/** Text with `code` in backticks. */
export const rich = (text) => String(text ?? '').split('`').map((part, i) => (i % 2 ? h('code', null, part) : part))

/** A link that opens another site. */
export const out = (url, ...children) => h('a', { href: url, rel: 'noopener', target: '_blank' }, ...children)

/** Text that somebody typed on GitHub: its web addresses become links, everything else stays plain text. */
export const linked = (text) => text.split(/(\[[^\]]+\]\(https?:\/\/[^\s)]+\)|https?:\/\/[^\s<>]*[^\s<>.,;:!?)])/).map((part) => {
  const link = /^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/.exec(part)
  if (link) return out(link[2], link[1])
  return /^https?:\/\//.test(part) ? out(part, part.replace(/^https?:\/\/(www\.)?/, '')) : rich(part)
})

export const WORDS = { done: 'Done', assigned: 'Assigned', left: 'Left' }

/** The sign of a state. It has a shape of its own, so it also works without color. */
export function mark(state, withWord = false) {
  const sign = s('svg', { viewBox: '0 0 16 16', class: `mark ${state}`, role: 'img', 'aria-label': WORDS[state] },
    s('circle', { cx: 8, cy: 8, r: 6.5, class: 'ring' }),
    state === 'done' && s('path', { d: 'M4.7 8.3 7 10.6l4.3-4.9', class: 'tick' }),
    state === 'assigned' && s('path', { d: 'M8 1.5a6.5 6.5 0 0 1 0 13z', class: 'half' }))
  if (!withWord) return sign
  sign.setAttribute('aria-hidden', 'true')
  return h('span', { class: 'state' }, sign, WORDS[state])
}

/** A bar that shows how much is done, assigned and left. */
export const share = (counts, label) => h('div', { class: 'share', role: 'img', 'aria-label': `${label}: ${counts.done} done, ${counts.assigned} assigned, ${counts.left} left` },
  ['done', 'assigned', 'left'].map((k) => counts[k] > 0 && h('span', { class: k, style: `flex-grow:${counts[k]}` }, String(counts[k]))))

export const legend = (counts) => h('ul', { class: 'legend' }, Object.keys(WORDS).map((k) => h('li', null, mark(k), ` ${counts[k]} ${WORDS[k].toLowerCase()}`)))

export const day = (iso) => new Date(`${iso}T12:00:00`).toLocaleDateString('en-US', { day: 'numeric', month: 'long' })

/** What is left to do, as short points. */
export const bullets = (rows, show = rich) => h('ul', { class: 'bullets' }, rows.map((r) => h('li', null, show(r))))

/** A list with its title. Without rows there is no title either. */
export const listed = (title, rows) => (rows?.length ? [h('h3', null, title), bullets(rows)] : null)

/** Only a guess and a gap say so. Everything else is checked, worked out or decided. */
const DOUBT = { guessed: 'guess', measure: 'open' }
export const doubt = (state) => DOUBT[state] && h('span', { class: 'doubt' }, DOUBT[state])

/** The main sizes: [what, value, state]. */
export const sizes = (rows, head) => h('table', { class: 'sizes' }, head && h('caption', null, head),
  h('tbody', null, rows.map(([what, value, state]) => h('tr', null, h('th', { scope: 'row' }, what), h('td', null, rich(value), value !== 'measure it' && doubt(state))))))

/** A sheet over the page. It closes with its button, with Escape and with a click beside it. */
export function sheet(title, ...children) {
  const box = h('dialog', { class: 'sheet', 'aria-label': title }, h('header', null, h('h2', null, title), h('button', { type: 'button', onclick: () => box.close() }, 'Close')), h('div', { class: 'inside' }, children))
  box.addEventListener('close', () => box.remove())
  box.addEventListener('click', (e) => { if (e.target === box || e.target.closest('a[href^="#"]')) box.close() })
  document.body.append(box)
  box.showModal()
}
