// The drawings of the parts and the lines of the software overview.
import test from 'node:test'
import assert from 'node:assert/strict'
import { bounds, holeGroups, levels } from '../js/drawing.js'
import { route } from '../js/route.js'

test('the box around a part holds every shape and hole', () => {
  const part = { shapes: [{ t: 'rect', x: 0, y: 0, w: 85, h: 56 }, { t: 'circle', x: 85, y: 10, d: 8 }, { t: 'poly', pts: [[-3, 2], [0, 60]] }], holes: [{ x: 3.5, y: -1, d: 2.7 }] }
  assert.deepEqual(bounds(part), { x0: -3, x1: 89, y0: -2.35, y1: 60 })
})

test('holes of the same kind share a letter', () => {
  const groups = holeGroups([{ x: 0, y: 0, d: 3, kind: 'threaded', thread: 'M3', depth: 6 }, { x: 9, y: 0, d: 3, kind: 'through' }, { x: 0, y: 9, d: 3, kind: 'threaded', thread: 'M3', depth: 6 }])
  assert.deepEqual(groups.map((g) => [g.letter, g.name, g.holes.length]), [['A', 'M3 thread, 6 mm deep', 2], ['B', 'Ø3 mm hole', 1]])
})

test('size lines on one side do not lie on each other', () => {
  const size = (from, to) => ({ a: [from, 0], b: [to, 0], text: String(to - from), side: 'top' })
  const rows = levels([size(0, 100), size(0, 40), size(60, 100)], 'top', 4)
  assert.deepEqual(rows.map((row) => row.map((q) => q.text)), [['40', '40'], ['100']])
})

test('a line of the overview is straight when the boxes face each other and has two bends otherwise', () => {
  const box = (x, y) => ({ x0: x, x1: x + 100, y0: y, y1: y + 200 })
  assert.deepEqual(route(box(0, 0), box(300, 0), 'right'), [[100, 100], [300, 100]])
  assert.deepEqual(route(box(300, 0), box(0, 0), 'left'), [[300, 100], [100, 100]])
  assert.equal(route(box(0, 0), box(300, 900), 'right').length, 4)
  assert.deepEqual(route(box(0, 0), box(0, 300), 'down'), [[50, 200], [50, 300]])
  assert.deepEqual(route(box(0, 0), box(300, 300), 'down'), [[50, 200], [50, 250], [350, 250], [350, 300]])
})
