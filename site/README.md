# The website of the project

Plain HTML, CSS and JavaScript modules. There is no build step: GitHub Pages serves this folder as it is.

## Look at it on your laptop

    python -m http.server 8792 --directory site

Then open http://127.0.0.1:8792. The page needs a server, because it loads its data with `fetch`.

## Where things are

| Path | What it holds |
|---|---|
| `data/project.json` | Dates, teams, the four robot tabs, the order of the part cards |
| `data/tasks.json` | Everyone's tasks: goal, steps with details, result, links, numbers, checks |
| `data/robots/*.json` | One robot each: the short list on the page, the to-do points and main sizes of every job, what to buy in general words |
| `data/parts/*.json` | One part we have each: drawings with every screw hole, main sizes, data sheets |
| `data/supplies.json` | The shopping list. Prices and uses are in `hardware/supplies/order-list.csv` |
| `data/software/areas.json` | The areas of the flowchart, the stages inside each, and the lines between the areas |
| `data/software/<area>.json` | The blocks and arrows of one area |
| `data/software/done.json` | Blocks that are built, each with the command that proves it |
| `data/software/chart.json` | All blocks and arrows in short form. A tool writes it, never a person |
| `data/status.json` | The state of the task issues and the team's updates. The publish job writes it |
| `js/`, `css/` | The page itself |

The page shows only short points. Everything longer is in two other places, and the page links to it:

| Path | What it holds |
|---|---|
| [`docs/notes/`](../docs/notes/) | Every job, block, part and thing to buy in full: numbers, reasons, sources, versions, licenses |
| `<task folder>/TASK.md` | The same task next to its files. `tools/task-pages.mjs` writes it from `data/tasks.json`, never a person |

## How a color is decided

- **Green:** the block is in `done.json`, or the GitHub issue of its task is closed as completed.
- **Orange:** a task covers it, and the task is still open.
- **Red:** nobody has it yet.

A job of a robot follows the same rule. So nobody paints a block by hand: close the issue, and the page follows.
A step with a tick in the issue also gets its tick on the page.

## Post an update for the team

Bhavya opens a new issue with the template "Update": the title is the headline, and each line below it is one point. About two minutes later it's at the top of the first page.
The page shows the three newest updates that are open. Edit the issue to change one, close it to take it off the page.
It only shows issues with the label `update` that the owner of the repository wrote.

## Change something

1. Edit the JSON file.
2. Did you change anything in `data/software/`? Then run `node site/tools/chart.mjs`. Did you change `data/tasks.json`? Then run `node site/tools/task-pages.mjs`.
3. Did you add or rename a job, a block or a part? Then add or rename its heading in `docs/notes/` too. The page links to the heading.
4. Run `node site/tools/check-data.mjs`. It finds wrong ids, dead paths, missing notes, sizes that do not match their drawing, and text that is too long.
5. Run `node --test "site/tests/*.test.mjs"`.

Keep it short: one to four points of what to do, at most two points of what is pending. A point is one line.
Every number needs a source. The source goes into the notes. A guess is marked as a guess, and "measure" means that somebody has to measure it first.
Never put a last name or an e-mail address into these files. The site is public.
