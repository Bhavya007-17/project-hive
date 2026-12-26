// Writes the TASK.md in the folder of each task, so that the task also lies next to its files.
// The website shows the same text. Run it after you change a task: node site/tools/task-pages.mjs
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { anchor, voice } from '../js/data.js'

const REPO = new URL('../../', import.meta.url), DATA = new URL('../data/', import.meta.url)
const read = (name) => JSON.parse(readFileSync(new URL(name, DATA), 'utf8'))
const part = (title, rows) => (rows?.length ? `\n## ${title}\n\n${rows.join('\n')}\n` : '')
const points = (title, rows) => part(title, rows?.map((row) => `- ${row}`))

function page(t, site, titles, say) {
  const up = '../'.repeat(t.folder.split('/').length)
  return `# ${t.title}

${t.goal}

${say.from} The same page with check boxes is on the website: ${site}#tasks/${t.id}
${part('Steps', t.steps.map(([name, line, more], i) => `${i + 1}. **${name}:** ${line}\n${more.map((m) => `   - ${m}`).join('\n')}`))}${points(say.result, t.result)}${
points('Links', [...t.links.map((x) => `[${x.name}](${x.url ?? up + x.path})`), `[Setup guide](${up}docs/setup.md)`, `[How to get your stuff on GitHub](${up}CONTRIBUTING.md)`])}${
part('Numbers', ['| What | Value |', '| --- | --- |', ...t.numbers.map(([what, value]) => `| ${what} | ${value} |`)])}${
points('Sizes for each part', t.jobs.map((id) => `[${titles.get(id)}](${up}docs/notes/${id.split('/')[0]}.md#${anchor(titles.get(id))})`))}${
points(say.check, t.check)}${points('Working with the others', t.wait)}${points(say.skip, t.skip)}${say.ask && `\n${say.ask}\n`}
This page is made from \`site/data/tasks.json\`. Change it there, then run \`node site/tools/task-pages.mjs\`.
`
}

/** Every task page: its path in the repository and its text. */
export function taskPages() {
  const { repository, robots, lead } = read('project.json'), [, owner, name] = new URL(repository).pathname.split('/')
  const titles = new Map(robots.flatMap(({ file }) => read(`robots/${file}.json`).jobs.map((j) => [`${file}/${j.id}`, j.title])))
  const tasks = read('tasks.json')
  return tasks.map((t) => [`${t.folder}/TASK.md`, page(t, `https://${owner.toLowerCase()}.github.io/${name}/`, titles, voice(t, tasks, lead))])
}

if (process.argv[1]?.endsWith('task-pages.mjs')) {
  const pages = taskPages()
  for (const [path, text] of pages) {
    mkdirSync(new URL('.', new URL(path, REPO)), { recursive: true })
    writeFileSync(new URL(path, REPO), text)
  }
  console.log(`${pages.length} task pages written`)
}
