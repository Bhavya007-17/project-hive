// The colors of the site: green is done, orange is assigned, red is left.
import test from 'node:test'
import assert from 'node:assert/strict'
import { address, anchor, connect, count, nameOf, namesOf, pieces, sectionOf, stateOf, taskState, voice } from '../js/data.js'
import { statusOf, updatesOf } from '../tools/read-issues.mjs'

const task = (id, more = {}) => ({ id, who: 'Anna', jobs: [], blocks: [], ...more })
const issue = (state, reason = null) => ({ number: 1, state, reason, url: '' })

test('a task is done only when its issue was closed as completed', () => {
  const state = (one) => taskState(task('e1'), { issues: one ? { e1: one } : {} })
  assert.equal(state(null), 'assigned')
  assert.equal(state(issue('open')), 'assigned')
  assert.equal(state(issue('closed', 'not_planned')), 'assigned')
  assert.equal(state(issue('closed', 'completed')), 'done')
  assert.equal(taskState(task('e1', { who: '' }), { issues: {} }), 'left')
})

test('a thing with two tasks is done when both are done', () => {
  const both = [task('e1'), task('e2')], closed = issue('closed', 'completed')
  assert.equal(stateOf(both, { issues: { e1: closed } }), 'assigned')
  assert.equal(stateOf(both, { issues: { e1: closed, e2: closed } }), 'done')
  assert.equal(stateOf([], { issues: {} }), 'left')
})

test('a task that nobody has is left, names nobody and has no date', () => {
  const open = task('s1', { who: '' }), taken = task('s2'), status = { issues: {} }
  assert.equal(stateOf([open], status), 'left')
  assert.equal(stateOf([open, taken], status), 'assigned')
  assert.equal(nameOf(open), 'Open')
  assert.equal(nameOf(taken), 'Anna')
  assert.deepEqual(namesOf([{ owners: [open, taken] }]), ['Anna'])
  const say = voice(open, [open, taken], 'Bhavya D.')
  assert.equal(say.due, '')
  assert.equal(say.ask, 'Want this one? Tell me on Discord.')
})

const small = (more = {}) => connect({
  project: {},
  tasks: [task('e1', { jobs: ['mule/pins'], blocks: ['mule.firmware'] }), task('e2', { blocks: ['rover.arm'] })],
  robots: [{ id: 'mule', jobs: [{ id: 'pins' }, { id: 'covers' }, { id: 'labels' }], list: [{ title: 'Wiring', items: [{ name: 'Wheel control', jobs: ['pins', 'covers'] }, { name: 'Labels', jobs: ['labels'] }] }] }],
  chart: { areas: [{ id: 'app', in_work: true }, { id: 'pages' }], blocks: [{ id: 'mule.firmware' }, { id: 'rover.arm' }, { id: 'pages.schemas' }, { id: 'pages.lists' }, { id: 'app.open' }] },
  done: { 'pages.schemas': { proof: 'node tools/check-contracts.mjs' } },
  status: { issues: {} },
  ...more
})
const states = (map) => [...map.values()].map((x) => x.state)

test('jobs and blocks take their state from their tasks, and finished blocks are green', () => {
  const hive = small({ status: { issues: { e1: issue('closed', 'completed') } } })
  assert.deepEqual(states(hive.jobs), ['done', 'left', 'left'])
  assert.deepEqual(states(hive.blocks), ['done', 'assigned', 'done', 'left', 'assigned'])
  assert.deepEqual(count(states(hive.blocks)), { done: 2, assigned: 2, left: 1 })
})

test('a person stands once on the flowchart, and nobody stands where nobody works', () => {
  const hive = small()
  assert.deepEqual(namesOf([...hive.blocks.values()]), [...new Set(hive.tasks.map((t) => t.who))])
  assert.deepEqual(namesOf([hive.blocks.get('pages.schemas')]), [])
})

test('a block of an area in work says so until it is done, and a block with a task never does', () => {
  const now = (hive, id) => [hive.blocks.get(id).state, hive.blocks.get(id).now]
  assert.deepEqual(now(small(), 'app.open'), ['assigned', true])
  assert.deepEqual(now(small({ done: { 'app.open': { proof: 'npm test' } } }), 'app.open'), ['done', false])
  assert.deepEqual(now(small({ tasks: [task('s1', { blocks: ['app.open'] })] }), 'app.open'), ['assigned', false])
  assert.deepEqual(now(small(), 'pages.lists'), ['left', false])
})

test('a line of a robot is assigned as soon as one of its jobs is, and done only when all are', () => {
  const lines = (hive) => hive.lists.get('mule')[0].items.map((line) => line.state), closed = issue('closed', 'completed')
  assert.deepEqual(lines(small()), ['assigned', 'left'])
  assert.deepEqual(lines(small({ status: { issues: { e1: closed } } })), ['assigned', 'left'])
  const both = [task('e1', { jobs: ['mule/pins', 'mule/covers'] })]
  assert.deepEqual(lines(small({ tasks: both, status: { issues: { e1: closed } } })), ['done', 'left'])
})

test('a link into the notes uses the address that GitHub gives to the heading', () => {
  assert.equal(anchor('Set up the Pi 5'), 'set-up-the-pi-5')
  assert.equal(anchor("Rover's base, wheels + axles (2 of 4)"), 'rovers-base-wheels--axles-2-of-4')
  assert.equal(anchor('Holes for the LiDAR: Ø3.2 × 8 mm_v2'), 'holes-for-the-lidar-ø32--8-mm_v2')
})

test('issues become the state of the tasks', () => {
  const row = (number, title, more = {}) => ({ number, title, state: 'open', html_url: `https://example.org/${number}`, ...more })
  const status = statusOf([
    row(9, 'e1: Wheel motors', { state: 'closed', state_reason: 'completed' }),
    row(4, 'e1: Wheel motors'),
    row(5, 'Problem with e1: motor'),
    row(6, 's2: Fleet service', { pull_request: {} }),
    row(7, 'm4: Drone body')
  ], '2027-01-05T10:00:00Z')
  assert.deepEqual(status, { read_at: '2027-01-05T10:00:00Z', issues: {
    e1: { number: 9, state: 'closed', reason: 'completed', url: 'https://example.org/9' },
    m4: { number: 7, state: 'open', reason: null, url: 'https://example.org/7' }
  } })
})

test('an update shows up only when the owner of the repository wrote it and it is open, newest first', () => {
  const post = (number, more = {}) => ({ number, title: `Update ${number}`, state: 'open', html_url: `https://github.com/x/y/issues/${number}`, user: { login: 'lead' }, created_at: `2027-01-0${number}T15:00:00Z`, body: 'One line', ...more })
  const all = updatesOf([post(1), post(2, { state: 'closed' }), post(3, { user: { login: 'someone' } }), post(4, { pull_request: {} }), post(5), post(6, { user: null })], 'lead')
  assert.deepEqual(all.map((u) => u.title), ['Update 5', 'Update 1'])
  assert.deepEqual(all[1], { title: 'Update 1', on: '2027-01-01', url: 'https://github.com/x/y/issues/1', lines: ['One line'] })
})

test('the text of an update becomes short plain lines, and its day is the one in Virginia', () => {
  const [one] = updatesOf([{ title: 'News', state: 'open', html_url: '', user: { login: 'lead' }, created_at: '2027-01-06T03:30:00Z',
    body: '<!-- a hint\nover two lines -->\r\n## Lab\r\n\r\n- We meet at **5 pm**\n* Bring a laptop\n1. Read https://example.org/a-b\n---\n![photo](https://example.org/p.png)\n- \n5 - 1 people come' }], 'lead')
  assert.equal(one.on, '2027-01-05')
  assert.deepEqual(one.lines, ['Lab', 'We meet at 5 pm', 'Bring a laptop', 'Read https://example.org/a-b', '5 - 1 people come'])
  assert.deepEqual(updatesOf([{ title: 'Only a title', state: 'open', html_url: '', user: { login: 'lead' }, created_at: '2027-01-06T12:00:00Z', body: null }], 'lead')[0].lines, [])
})

test('a stuck member asks the leads of the group first, and Bhavya only once', () => {
  const tasks = [{ who: 'John', group: 'mechanical', lead: true }, { who: 'Bhavya D.', group: 'mechanical', lead: true }, { who: 'Nischay R.', group: 'mechanical' }]
  assert.equal(voice(tasks[2], tasks, 'Bhavya D.').ask, 'Stuck? Ask John first, then me, on Discord.')
  assert.equal(voice(tasks[0], tasks, 'Bhavya D.').ask, 'Stuck? Ask me, on Discord.')
})

test('a text can hold links and code, and the rest stays as it is', () => {
  assert.deepEqual(pieces('Read [our list](#supplies) and set `GP18`, then stop.'), ['Read ', { name: 'our list', to: '#supplies' }, ' and set ', { code: 'GP18' }, ', then stop.'])
  assert.deepEqual(pieces('4 [mm] (about)'), ['4 [mm] (about)'])
})

test('a file of the repository gets its address on GitHub, pages of the site and other sites keep theirs', () => {
  const repository = 'https://github.com/x/y'
  assert.equal(address('firmware/wheels/README.md', repository), `${repository}/blob/main/firmware/wheels/README.md`)
  assert.equal(address('#tasks/e1', repository), '#tasks/e1')
  assert.equal(address('https://example.org/a', repository), 'https://example.org/a')
})

test('a section of the notes ends at the next heading of its level, and a comment in code is no heading', () => {
  const text = '# Mule\n\n## Wiring\n\nAll wires.\n\n### Red button & relay\n\nPress it.\n\n```\n# not a heading\n```\n\n### Motors\n\nFour.\n\n## Lab\n'
  assert.equal(sectionOf(text, 'red-button--relay'), 'Press it.\n\n```\n# not a heading\n```')
  assert.equal(sectionOf(text, 'motors'), 'Four.')
  assert.match(sectionOf(text, 'wiring'), /^All wires\.[\s\S]*Four\.$/)
  assert.equal(sectionOf(text, 'nothing'), '')
})
