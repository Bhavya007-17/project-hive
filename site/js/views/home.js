// The first page: news for the team, how far each part is, and everybody's name.
import { h, mark, share, day, out, linked, bullets } from '../dom.js'
import { count, once } from '../data.js'
import { nowText } from './software.js'

const SHOWN = 3, LINES = 8

/** One update: its day, its title and its lines. */
const update = (u) => h('li', null, h('time', { datetime: u.on }, day(u.on)), h('div', null, h('h3', null, out(u.url, u.title)),
  u.lines.length === 1 ? h('p', null, linked(u.lines[0])) : u.lines.length > 0 && bullets(u.lines.slice(0, LINES), linked),
  u.lines.length > LINES && h('p', null, out(u.url, 'Read the rest on GitHub'))))

function updates(hive) {
  const all = hive.status.updates ?? []
  return all.length > 0 && h('section', { class: 'updates' }, h('h2', null, 'Updates'), h('ul', null, all.slice(0, SHOWN).map(update)),
    all.length > SHOWN && h('p', null, out(`${hive.project.repository}/issues?q=label%3Aupdate`, 'All updates')))
}

export default async function homePage({ hive }) {
  const p = hive.project
  const states = (tab) => (tab === 'software' ? [...hive.blocks.values()] : hive.lists.get(tab).flatMap((g) => g.items)).map((x) => x.state)
  return {
    node: h('div', { class: 'page home' },
      h('header', { class: 'intro' }, h('h1', null, 'Project Hive'), h('p', { class: 'lead' }, 'A drone, a rover and a mule team up to bring one red box home.')),
      updates(hive),
      h('ul', { class: 'bars' }, p.teams.filter((t) => t.id === t.tab).map((t) => h('li', null, h('a', { href: `#${t.tab}` }, h('h2', null, t.title), share(count(states(t.tab)), t.title))))),
      h('ul', { class: 'row' }, ['done', 'assigned', 'left'].map((k) => h('li', null, mark(k, true)))),
      h('p', { class: 'now' }, nowText(hive)),
      h('section', { class: 'names' }, h('h2', null, `Find your name and get your task done by ${day(p.due)}.`),
        h('div', null, p.teams.map((team) => h('section', null, h('h3', null, team.title), h('ul', null, once(hive.tasks.filter((t) => t.team === team.id)).map((t) =>
          h('li', null, h('a', { href: `#tasks/${t.id}` }, t.who)))))))))
  }
}
