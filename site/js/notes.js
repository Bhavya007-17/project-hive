// The long notes: Markdown files in the folder notes. The page shows one section of them in a sheet.
import { marked } from './vendor/marked.esm.js'
import { address, anchor, sectionOf } from './data.js'
import { h, repositoryUrl, sheet } from './dom.js'

const files = new Map()
const load = (file) => {
  if (!files.has(file)) files.set(file, fetch(`notes/${file}.md`, { cache: 'no-cache' }).then((r) => (r.ok ? r.text() : Promise.reject(new Error(`${file} answered ${r.status}`)))))
  return files.get(file)
}

/** A link of the notes: another section opens in a sheet, a file of the repository opens on GitHub. */
function repair(a, file) {
  const to = a.getAttribute('href')
  if (/^https?:/.test(to)) return Object.assign(a, { target: '_blank', rel: 'noopener' })
  const url = new URL(to, `https://site/site/notes/${file}.md`), other = /^\/site\/notes\/(.+)\.md$/.exec(url.pathname)?.[1]
  if (!other) return Object.assign(a, { href: address(url.pathname.slice(1) + url.hash, repositoryUrl()), target: '_blank', rel: 'noopener' })
  a.replaceWith(note(other, url.hash ? decodeURIComponent(url.hash.slice(1)) : '', a.textContent))
}

async function show(file, id, box) {
  const text = sectionOf(await load(file), id)
  const page = new DOMParser().parseFromString(marked.parse(text || 'There is no text here yet.'), 'text/html').body
  for (const a of page.querySelectorAll('a[href]')) repair(a, file)
  for (const t of page.querySelectorAll('table')) t.replaceWith(h('div', { class: 'scroll' }, t.cloneNode(true)))
  box.replaceChildren(...page.childNodes)
}

/** A button that opens one section of the notes. `heading` is its title or its address. */
export const note = (file, heading, words = heading) => h('button', {
  class: 'link', type: 'button',
  onclick: () => {
    const box = h('div', { class: 'note' }, h('p', null, 'Loading.'))
    sheet(words, box)
    show(file, anchor(heading), box).catch((error) => { console.error(error); box.replaceChildren(h('p', null, 'The notes did not load. Reload the page.')) })
  }
}, words)
