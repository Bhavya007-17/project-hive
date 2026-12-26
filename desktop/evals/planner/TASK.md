# Test the planner

Write 40 goals for the robots and a script that checks how well an AI plans them.

Bhavya assigned this to Quinlan B. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s5

## Steps

1. **First question:** Get your own campus key, ask one question. Steps 2 and 3 need no key.
   - Do steps 1 and 5 of the setup guide
   - Your package `hive_planner_eval` is there with a first test. Check that `uv run pytest desktop/evals` passes
   - Off campus, turn on the VT VPN. Sign in at `llm.arc.vt.edu` with your VT account
   - Make a key under Settings, Account, API keys. It's free, and you only see it once
   - Put it into a file `.env` at the top of the repository. The two lines are under "Numbers"
   - The key is yours alone. Never share it, never commit it. Error 401 or 403? Wrong key or no VPN
2. **Goals:** Write 40 goals: clear ones, unclear ones and impossible ones.
   - Add some questions that don't need a plan
   - For each, write the right kind of answer (plan, question, refusal, plain answer), what it needs and what it can't have
3. **Checker:** Write plain code that says if an answer is right or wrong.
   - Does the answer fit the format? Are the steps complete, and in a possible order?
   - Is every step proved by a look?
   - Try it on `contracts/executive/examples/plan_draft--first-stage.json`, on good answers and on ones you broke
4. **Run it:** Try three campus models. The cluster is down January 11 to 15.
   - Put it together in Inspect AI with a short prompt of your own that describes the robots
   - Inspect AI reads the `.env` file by itself
5. **Results:** Put the scores in one table.
   - Name the model, the date and the number of runs
   - The table goes into the README

## What I need from you

- The goals and the checker, with tests
- The table of results

## Links

- [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai)
- [Campus models](https://docs.arc.vt.edu/ai/011_llm_api_arc_vt_edu.html)
- [Plan format](../../../contracts/executive/plan_draft.schema.json)
- [Setup guide](../../../docs/setup.md)
- [How to get your stuff on GitHub](../../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| First three models | DeepSeek-V4.1-Flash, GLM-5.3, gpt-oss-120b. Check their exact names on the day |
| File `.env`, line 1 | `ARC_LLM_API_KEY=` and your key |
| File `.env`, line 2 | `ARC_LLM_BASE_URL=https://llm-api.arc.vt.edu/api/v1/` |
| Model name in Inspect AI | for example `openai-api/arc-llm/gpt-oss-120b` |
| Settings | temperature 0.2, streamed, up to 16,000 tokens, stop after 3 minutes |
| At the same time | at most 4 calls, at most 2 to one model |
| Good enough | about 90 %. That's a first value, your table will show if it makes sense |
| A plan | at most 30 tasks, each with at least one check that proves it |

## You're done when

- `uv run pytest desktop/evals` passes without a network and without a key
- The checker accepts the example plan as the first part of a delivery, and catches every mistake you planted
- "Bring me the red box" needs, in order: search, find, match gray to red, place mule, pick, load, carry, prove
- Checking the saved answers a second time gives the same numbers
- The table names model, date and number of runs

## Not part of your task

- Picking the model. I do that with your table
- The Executive and its own prompt

Stuck? Ask Adam E. first, then me, Bhavya.

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
