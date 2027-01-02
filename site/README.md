# Website

The pages at https://bhavya007-17.github.io/project-hive/. Plain HTML, CSS and JavaScript, no build step.

- **Look at it:** `python -m http.server 8792 --directory site`, then open http://127.0.0.1:8792
- **Post an update:** open an issue with the template [Update](https://github.com/Bhavya007-17/project-hive/issues/new?template=update.md). The title is the headline, each line is one point. Two minutes later it's on the first page. Close the issue to take it off
- **Turn a task green:** Bhavya closes its issue as completed. The squares on the flowchart follow

## Change something

1. Edit its file in `data/`
2. Changed the flowchart? Run `node site/tools/chart.mjs`
3. New or renamed job, block or part? Give its long text in `notes/` the same heading
4. Run `node site/tools/check-data.mjs` and `node --test "site/tests/*.test.mjs"`

| File in `data/` | What's in it |
| --- | --- |
| `tasks.json` | Everyone's tasks |
| `robots/` | What to do on each robot |
| `buy.json`, `supplies.json` | What we buy |
| `parts/` | The parts we have, with every screw hole |
| `setup.json` | The Setup page |
| `software/` | The flowchart. `done.json` lists the finished blocks and the command that proves each |
| `bricks.json` | The Bricks page. Never by hand: `uv run python site/tools/bricks.py` writes it from the Composer's library |
| `project.json` | Dates, teams, tabs |

Every push to `main` publishes the site, and also draws the flowchart for the front page on GitHub.

A point is one line, every number has its source in `notes/`, and a guess is marked as a guess. No last names and no email addresses, the site is public.
