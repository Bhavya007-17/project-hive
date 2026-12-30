// The picture of the software flowchart on GitHub's front page.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { connect, count } from '../js/data.js'
import { foldersOf, picture } from '../tools/flowchart.mjs'

const read = (name) => JSON.parse(readFileSync(new URL(`../data/${name}`, import.meta.url), 'utf8'))
const hive = (issues = {}, tasks = read('tasks.json')) => connect({ project: read('project.json'), tasks, robots: [], chart: read('software/chart.json'), done: read('software/done.json'), status: { issues } })
const times = (text, part) => text.split(part).length - 1
const squares = (text) => Object.fromEntries(['done', 'assigned', 'left'].map((state) => [state, times(text, `class="${state}" `)]))

test('the picture has a box for every area and the same squares as the website', () => {
  const before = hive(), after = hive({ s1: { number: 1, state: 'closed', reason: 'completed', url: '' } })
  for (const one of [before, after]) assert.deepEqual(squares(picture(one)), { ...count([...one.blocks.values()].map((b) => b.state)) })
  assert.ok(squares(picture(after)).done > squares(picture(before)).done)
  assert.equal(times(picture(before), 'class="area" '), before.chart.areas.length)
})

test('a task that touches two areas brings its folder only to the first', () => {
  const task = { blocks: ['network.gateway', 'safety.caps'], facts: [['Code', '[desktop/gateway/ground](desktop/gateway/ground)']] }
  assert.deepEqual(foldersOf({ id: 'network', folder: 'desktop/network' }, [task]), ['desktop/network', 'desktop/gateway'])
  assert.deepEqual(foldersOf({ id: 'safety', folder: 'robots' }, [task]), ['robots'])
})

test('a name with a special character does not break the picture', () => {
  const tasks = read('tasks.json')
  tasks.find((t) => t.id === 's1').who = 'A & <B>'
  assert.ok(picture(hive({}, tasks)).includes('A\u00a0&amp;\u00a0&lt;B&gt;'))
})
