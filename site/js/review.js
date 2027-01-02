// What somebody found while checking the bricks, and the report they send. No page parts, so the tests can read it.
export const VERDICTS = [['right', 'Looks right'], ['wrong', 'Something is wrong'], ['unsure', 'Not sure']]
const WORDS = new Map(VERDICTS)

/** What somebody said about a brick. It counts only for the card they read: after a change they have to look again. */
export const markOf = (item, marks) => (marks[item.id]?.shown === item.shown && WORDS.has(marks[item.id].verdict) ? marks[item.id] : null)
export const changed = (item, marks) => Boolean(marks[item.id]) && marks[item.id].shown !== item.shown

export const checked = (items, marks) => items.filter((item) => markOf(item, marks)).length

/** The report as Markdown: what is wrong comes first, the command for the approval last. */
export function report({ name, on, items, marks }) {
  const having = (verdict) => items.filter((item) => markOf(item, marks)?.verdict === verdict)
  const open = items.filter((item) => !markOf(item, marks)), right = having('right')
  const sign = (item) => `${item.id}@${item.hash.replace('sha256:', '').slice(0, 8)}`
  const said = (item) => marks[item.id].note?.trim().replace(/\s+/g, ' ') || 'no note'
  const plain = (item) => item.id                          // nobody read the text of today, so it gets no sign
  const part = (title, list, more = () => '', id = sign) => (list.length ? [`## ${title}: ${list.length}`, '', ...list.map((item) => `- \`${id(item)}\`${more(item)}`), ''] : [])
  const ready = right.filter((item) => !item.approved_by)
  return [
    `# Bricks checked by ${name.trim() || 'somebody without a name'}, ${on}`, '', `${items.length - open.length} of ${items.length} checked. The sign after @ is the start of the hash of the text they read.`, '',
    ...part('Something is wrong', having('wrong'), (item) => `: ${said(item)}`), ...part('Not sure', having('unsure'), (item) => `: ${said(item)}`), ...part('Looks right', right),
    ...part('Changed after the check, look again', open.filter((item) => changed(item, marks)), (item) => `, before: ${WORDS.get(marks[item.id].verdict) ?? 'no answer'}, ${said(item)}`, plain),
    ...part('Not checked', open.filter((item) => !changed(item, marks)), undefined, plain),
    ...(ready.length ? ['## Approve what looks right', '', 'Only Bhavya does this, in a terminal. The command refuses if one of them changed since:', '', '```', `uv run python -m hive_composer.library.review approve ${ready.map(sign).join(' ')}`, '```', ''] : [])
  ].join('\n')
}
