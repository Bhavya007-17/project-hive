// The frame of the site: tabs, addresses and the page that is open.
import { h, link, setRepository } from './dom.js'
import { loadAll } from './data.js'
import home from './views/home.js'
import robot from './views/robot.js'
import supplies from './views/supplies.js'
import software from './views/software.js'
import tasks from './views/tasks.js'
import setup from './views/setup.js'
import bricks from './views/bricks.js'

const TABS = [['home', 'Home'], ['drone', 'Drone'], ['mule', 'Mule'], ['rover', 'Rover'], ['arm', 'Arm'], ['supplies', 'Supplies'], ['software', 'Software'], ['tasks', 'Tasks']]
const VIEWS = { home, drone: robot, mule: robot, rover: robot, arm: robot, supplies, software, tasks, setup, bricks }
const UNLISTED = { setup: 'Setup', bricks: 'Bricks' }                 // pages without a tab
const main = document.querySelector('#main')
let hive, open = null

/** "#mule/mule-cad-frame" is the tab mule with the entry mule-cad-frame. */
const address = () => {
  const [tab, ...rest] = decodeURIComponent(location.hash.slice(1)).split('/')
  return VIEWS[tab] ? { tab, entry: rest.join('/') || null } : { tab: 'home', entry: null }
}

async function show() {
  const { tab, entry } = address()
  document.querySelector('.sheet[open]')?.close()
  for (const link of document.querySelectorAll('[data-tabs] a')) {
    if (link.hash === `#${tab}`) { link.setAttribute('aria-current', 'page'); link.scrollIntoView({ block: 'nearest', inline: 'nearest' }) } else link.removeAttribute('aria-current')
  }
  document.title = tab === 'home' ? 'Project Hive' : `${TABS.find(([id]) => id === tab)?.[1] ?? UNLISTED[tab]}, Project Hive`
  if (open?.tab === tab && open.page.go) return open.page.go(entry)
  open?.page.close?.()
  try {
    const page = await VIEWS[tab]({ hive, tab, entry })
    if (address().tab !== tab) return page.close?.()
    open = { tab, page }
    document.body.dataset.tab = tab
    main.replaceChildren(page.node)
    scrollTo(0, 0)
    page.go?.(entry, true)
  } catch (error) {
    console.error(error)
    main.replaceChildren(h('p', { class: 'wait' }, `This page didn't load: ${error.message}. Check your connection and reload.`))
  }
}

document.querySelector('[data-tabs]').append(...TABS.map(([id, name]) => h('a', { href: `#${id}` }, name)))
document.querySelector('[data-skip]').addEventListener('click', () => main.focus())

try {
  hive = await loadAll()
  setRepository(hive.project.repository)
  const read = hive.status.read_at
  document.querySelector('[data-foot]').append(
    h('p', null, 'Project Hive, CRO Labs at Virginia Tech. ', link(hive.project.repository, 'Code on GitHub'), read && `. Updated ${new Date(read).toLocaleString('en-US', { dateStyle: 'long', timeStyle: 'short' })}`))
  addEventListener('hashchange', show)
  await show()
} catch (error) {
  console.error(error)
  main.replaceChildren(h('p', { class: 'wait' }, `The site data didn't load: ${error.message}. Opened the file straight from your disk? Start a small web server in the folder site: python -m http.server`))
}
