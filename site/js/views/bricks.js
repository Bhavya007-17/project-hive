// Every brick and skill of the Composer. Somebody reads them, compares them with the code and sends a report.
import { h, link, facts, bullets, rich } from '../dom.js'
import { load } from '../data.js'
import { VERDICTS, changed, checked, markOf, report } from '../review.js'

/** What somebody marked stays in their own browser until they send the report. */
const KEY = 'hive-bricks'
let unsaved = null                                       // everything they said, in a browser that saves nothing
function kept() {
  if (unsaved) return unsaved
  try { const all = JSON.parse(localStorage.getItem(KEY)); return { name: all?.name ?? '', marks: all?.marks ?? {} } } catch { return { name: '', marks: {} } }
}
function keep(change) {
  const all = { ...kept(), ...change }
  try { localStorage.setItem(KEY, JSON.stringify(all)); unsaved = null } catch (error) { console.error(error); unsaved = all }
  for (const p of document.querySelectorAll('.unsaved')) p.hidden = !unsaved
}
const warning = () => h('p', { class: 'unsaved', role: 'alert', hidden: !unsaved }, "Your browser doesn't save your answers. Download your report before you close or reload this page.")

const progress = (items) => { const n = checked(items, kept().marks); return [h('progress', { max: items.length, value: n, 'aria-hidden': 'true' }), `${n} of ${items.length} checked`] }

function overview(groups) {
  const items = groups.flatMap((g) => g.items), said = h('span', { role: 'status' })
  const name = h('input', { type: 'text', id: 'reviewer', autocomplete: 'given-name', value: kept().name, oninput: () => keep({ name: name.value }) })
  const text = () => report({ name: name.value, on: new Date().toLocaleDateString('en-CA'), items, marks: kept().marks })
  const download = () => {
    const a = h('a', { href: URL.createObjectURL(new Blob([text()], { type: 'text/markdown' })), download: 'bricks-report.md' })
    a.click(); URL.revokeObjectURL(a.href); said.textContent = 'Downloaded'
  }
  const copy = () => navigator.clipboard.writeText(text()).then(() => { said.textContent = 'Copied' }, () => { said.textContent = "Your browser doesn't let me copy. Download it instead." })
  return h('div', { class: 'page' },
    h('a', { class: 'back', href: '#software/composer.bricks' }, 'Composer'),
    h('header', { class: 'intro' }, h('h1', null, 'Bricks and skills'),
      h('p', { class: 'lead' }, "A brick tells Hive what a line of robot code means. A skill says what Hive may then do, how fast, and how it's tested first. Hive uses none of them before somebody has checked it and I've approved it."), warning()),
    h('div', { class: 'split' },
      h('div', null,
        h('ul', { class: 'groups' }, groups.map((g) => h('li', null, h('a', { href: `#bricks/${g.id}` }, h('h2', null, g.title)), h('p', null, rich(g.why)), h('p', { class: 'count' }, progress(g.items)))))),
      h('aside', null,
        h('section', null, h('h2', null, 'How to check one'), h('ol', { class: 'how' }, ['Read what it says.', "Open the code. Do those lines really show it?", 'Would the first test notice if it was wrong?', 'Pick an answer, and write down what bothers you.'].map((x) => h('li', null, x)))),
        h('section', null, h('h2', null, "It's wrong when"), bullets(["the code doesn't show what the brick says", "another kind of robot has the same code", "the first test wouldn't notice a mistake", "a number is higher than you'd try standing next to the robot"])),
        h('section', null, h('h2', null, 'Your report'),
          h('p', { class: 'count' }, progress(items)),
          h('label', { for: 'reviewer' }, 'Your first name'), name,
          h('p', { class: 'buttons' }, h('button', { type: 'button', onclick: download }, 'Download report'), h('button', { type: 'button', onclick: copy }, 'Copy report'), said),
          h('p', null, 'Send it to me on Discord. Your answers stay in this browser only, so download it before you switch laptops.')))))
}

function answer(item) {
  const box = h('fieldset', { class: 'answer' }, h('legend', { class: 'hide' }, `Your answer for ${item.id}`)), now = markOf(item, kept().marks), before = kept().marks[item.id]
  const note = h('textarea', { rows: 2, 'aria-label': `Your note on ${item.id}`, placeholder: 'What bothers you?', value: before?.note ?? '', oninput: () => { const mark = markOf(item, kept().marks); if (mark) save(mark.verdict) } })
  const old = h('p', { hidden: !changed(item, kept().marks) }, h('strong', null, 'This one changed after you checked it. Please look again.'))
  const show = (verdict) => { if (verdict) box.dataset.verdict = verdict; note.hidden = verdict === 'right' || !verdict && !before?.note }
  const save = (verdict) => { keep({ marks: { ...kept().marks, [item.id]: { verdict, note: note.value, shown: item.shown } } }); old.hidden = true; show(verdict) }
  box.append(old, h('div', { class: 'row' }, VERDICTS.map(([id, words]) => h('label', null, h('input', { type: 'radio', name: item.id, checked: now?.verdict === id, onchange: () => save(id) }), words))), note)
  show(now?.verdict)
  return box
}

const one = (item) => h('article', { class: 'brick' },
  h('h2', null, item.title ?? item.says),
  h('p', { class: 'id' }, item.kind === 'brick' ? 'Brick ' : 'Skill ', h('code', null, item.id), item.approved_by && `, approved by ${item.approved_by}`),
  facts([item.title && ['It says', item.says], item.ask && ['Ask yourself', item.ask], item.limits && ['Limits', item.limits], ['First test', item.test]].filter(Boolean)),
  item.code.length > 0 && h('dl', { class: 'facts code' }, h('dt', null, 'The code'), h('dd', null, item.code.map(([name, to]) => link(to, name)))),
  h('details', null, h('summary', null, 'Exact text'), h('pre', null, h('code', null, item.exact))),
  answer(item))

function groupPage(groups, g) {
  const next = groups[groups.indexOf(g) + 1]
  return h('div', { class: 'page' },
    h('a', { class: 'back', href: '#bricks' }, 'All bricks and your report'),
    h('header', { class: 'intro' }, h('h1', null, g.title), h('p', { class: 'lead' }, rich(g.why)), warning()),
    g.items.map(one),
    h('p', { class: 'next-area' }, next ? ['Next: ', h('a', { href: `#bricks/${next.id}` }, next.title)] : h('a', { href: '#bricks' }, 'Get your report')))
}

export default async function bricksPage() {
  const { groups } = await load('bricks.json'), node = h('div')
  return {
    node,
    go(entry, first) {
      const g = groups.find((x) => x.id === entry)
      node.replaceChildren(g ? groupPage(groups, g) : overview(groups))
      if (!first) scrollTo(0, 0)
    }
  }
}
