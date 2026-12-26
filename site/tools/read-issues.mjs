// Reads the state of the tasks and the team's updates from the GitHub issues and writes site/data/status.json.
// The workflow "website" runs this before it publishes. By hand: node site/tools/read-issues.mjs
import { readFileSync, writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

const DATA = new URL('../data/', import.meta.url)

/** The boxes of the steps in the text of an issue, in their order: true when the box is ticked. */
const ticks = (body) => [...(body ?? '').matchAll(/^\s*[-*] \[([ x])\] /gim)].map((m) => m[1] !== ' ')

/** An issue belongs to a task when its title starts with the task id, such as "e5: Drone wiring". The newest one counts. */
export function statusOf(issues, readAt) {
  const own = {}
  for (const issue of [...issues].sort((a, b) => a.number - b.number)) {
    const id = /^([mes]\d+):/.exec(issue.title)?.[1]
    if (id && !issue.pull_request) own[id] = { number: issue.number, state: issue.state, reason: issue.state_reason ?? null, url: issue.html_url, ticks: ticks(issue.body) }
  }
  return { read_at: readAt, issues: own }
}

/** The text of an update as short lines. Comments, pictures and the signs of Markdown lists, headings and bold text go away. */
const lines = (body) => (body ?? '').replace(/<!--[\s\S]*?-->/g, '').replace(/!\[[^\]]*\]\([^)]*\)|<img[^>]*>/g, '')
  .split(/\r?\n/).map((line) => line.replace(/^\s*(?:[-*+]|\d+\.|#+|>)\s+/, '').replaceAll('**', '').trim()).filter((line) => /[\p{L}\p{N}]/u.test(line))

/** News for the whole team: the open issues with the label "update" that the owner of the repository wrote, newest first. */
export function updatesOf(issues, owner) {
  return issues.filter((i) => i.state === 'open' && !i.pull_request && i.user?.login === owner).sort((a, b) => b.created_at.localeCompare(a.created_at)).map((i) => ({
    title: i.title, on: new Date(i.created_at).toLocaleDateString('en-CA', { timeZone: 'America/New_York' }), url: i.html_url, lines: lines(i.body)
  }))
}

async function readAll(repository, label, token) {
  const all = []
  for (let page = 1; ; page += 1) {
    const answer = await fetch(`https://api.github.com/repos/${repository}/issues?labels=${label}&state=all&per_page=100&page=${page}`, {
      headers: { accept: 'application/vnd.github+json', ...(token && { authorization: `Bearer ${token}` }) }
    })
    if (!answer.ok) throw new Error(`GitHub answered ${answer.status} for the issues of ${repository}`)
    const list = await answer.json()
    all.push(...list)
    if (list.length < 100) return all
  }
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const project = JSON.parse(readFileSync(new URL('project.json', DATA), 'utf8'))
  const repository = process.env.GITHUB_REPOSITORY ?? new URL(project.repository).pathname.slice(1)
  const [tasks, news] = await Promise.all(['task', 'update'].map((label) => readAll(repository, label, process.env.GITHUB_TOKEN)))
  const status = { ...statusOf(tasks, new Date().toISOString()), updates: updatesOf(news, repository.split('/')[0]) }
  writeFileSync(new URL('status.json', DATA), JSON.stringify(status, null, 2) + '\n')
  console.log(`${Object.keys(status.issues).length} task issues and ${status.updates.length} updates read from ${repository}`)
}
