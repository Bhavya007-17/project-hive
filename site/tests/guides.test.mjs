// The short guides on GitHub: everyone finds their folder, their task and their box on the flowchart.
import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { nameOf } from '../js/data.js'

const ROOT = fileURLToPath(new URL('../../', import.meta.url)), SITE = 'https://bhavya007-17.github.io/project-hive/'
const text = (path) => readFileSync(join(ROOT, path), 'utf8')
const data = (name) => JSON.parse(text(`site/data/${name}`))
const tasks = data('tasks.json'), chart = data('software/chart.json')
const coders = tasks.map((t) => ({ ...t, folder: t.facts.find(([name]) => name === 'Code')?.[1].match(/\]\(([^)]+)\)/)?.[1] })).filter((t) => t.folder)
const guides = execFileSync('git', ['ls-files', '--cached', '--others', '--exclude-standard', '*.md'], { cwd: ROOT, encoding: 'utf8' }).split('\n').filter((path) => path && !path.startsWith('site/notes/') && existsSync(join(ROOT, path)))

test('the front page names the folder of everyone who writes code', () => {
  for (const t of coders) assert.ok(text('README.md').includes(`| ${nameOf(t)} | [${t.title}](${SITE}#tasks/${t.id}) | [${t.folder}](${t.folder}) |`), t.id)
})

test('the guide of a folder links to its task and to its box on the flowchart', () => {
  const guideOf = (folder) => existsSync(join(ROOT, folder, 'README.md')) ? `${folder}/README.md` : guideOf(dirname(folder))
  for (const t of coders) assert.ok(text(guideOf(t.folder)).includes(`${SITE}#tasks/${t.id})`), t.id)
  for (const area of chart.areas.filter((a) => a.folder)) assert.match(text(guideOf(area.folder)), new RegExp(`${SITE}#software/${area.id}[.)]`), area.id)
})

test('every link in a guide leads somewhere', () => {
  const places = new Set(['', 'home', 'drone', 'mule', 'rover', 'arm', 'supplies', 'software', 'tasks', 'setup', ...tasks.map((t) => `tasks/${t.id}`), ...[...chart.areas, ...chart.blocks].map((x) => `software/${x.id}`)])
  for (const guide of guides) for (const [, link] of text(guide).matchAll(/\]\(([^)\s]+)\)/g)) {
    if (link.startsWith(SITE)) assert.ok(places.has(link.slice(SITE.length).replace('#', '')) || link.endsWith('flowchart.svg'), `${guide}: ${link}`)
    else if (!/^(https?:|#)/.test(link)) assert.ok(existsSync(join(ROOT, dirname(guide), link.split('#')[0])), `${guide}: ${link}`)
  }
})
