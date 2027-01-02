// The report about the bricks: nothing that nobody checked may look checked.
import test from 'node:test'
import assert from 'node:assert/strict'
import { changed, checked, markOf, report } from '../js/review.js'

const item = (id, more = {}) => ({ id, hash: `sha256:${id}0123456789`, shown: `sha256:${id}-card`, approved_by: null, ...more })
const say = (one, verdict, note = '') => ({ [one.id]: { verdict, note, shown: one.shown } })
const a = item('a'), b = item('b'), c = item('c'), d = item('d')
const of = (items, marks, name = 'Anna') => report({ name, on: '2027-01-09', items, marks })

test('an answer counts only for the card that was read', () => {
  const marks = say(a, 'right'), later = { ...a, shown: 'sha256:new' }
  assert.equal(markOf(a, marks).verdict, 'right')
  assert.equal(markOf(later, marks), null)
  assert.equal(changed(later, marks), true)
  assert.equal(changed(b, marks), false)
  assert.equal(checked([later, b], marks), 0)
  assert.doesNotMatch(of([later], marks), /approve|Looks right: /)
})

test('a brick that changed keeps its old answer in sight', () => {
  const text = of([{ ...a, shown: 'sha256:new' }, b], say(a, 'wrong', 'line 7 says otherwise'))
  assert.match(text, /0 of 2 checked/)
  assert.match(text, /## Changed after the check, look again: 1\n\n- `a`, before: Something is wrong, line 7 says otherwise\n/)
  assert.match(text, /## Not checked: 1\n\n- `b`\n/)     // no sign: nobody read that text
})

test('an answer that the page does not know is no answer', () => {
  assert.equal(checked([a], say(a, 'maybe')), 0)
  assert.match(of([a], say(a, 'maybe')), /## Not checked: 1/)
  assert.match(of([{ ...a, shown: 'sha256:new' }], say(a, 'maybe')), /before: no answer, no note/)
})

test('the report names every brick once, in its own part', () => {
  const text = of([a, b, c, d], { ...say(a, 'right'), ...say(b, 'wrong', 'line 7\nsays otherwise'), ...say(c, 'unsure') })
  assert.match(text, /^# Bricks checked by Anna, 2027-01-09/)
  assert.match(text, /3 of 4 checked/)
  assert.match(text, /## Something is wrong: 1\n\n- `b@b0123456`: line 7 says otherwise\n/)
  assert.match(text, /## Not sure: 1\n\n- `c@c0123456`: no note\n/)
  assert.match(text, /## Looks right: 1\n\n- `a@a0123456`\n/)
  assert.match(text, /## Not checked: 1\n\n- `d`\n/)
})

test('the command approves only what looks right and is not approved yet, and only in the text that was read', () => {
  const old = item('old', { approved_by: 'Bhavya' })
  const text = of([a, b, c, old], { ...say(a, 'right'), ...say(b, 'wrong'), ...say(c, 'right'), ...say(old, 'right') })
  assert.match(text, /review approve a@a0123456 c@c0123456\n/)
  assert.doesNotMatch(of([b], say(b, 'wrong')), /review approve/)   // without names the command would ask about everything
})
