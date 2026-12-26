# Models page

Finish the page where a person picks one AI model for each job, and get the campus models, the judges and the code readers working behind it.

Bhavya is doing this one. The same page with check boxes is on the website: https://bhavya007-17.github.io/project-hive/#tasks/s10

## Steps

1. **Keys:** Get both keys working without the page or the code ever showing them.
   - Keep the campus key in `~/.config/hive/arc.env`, readable only by me. Making a new key cancels the old one
   - Off campus, turn on the VT VPN first. The campus models refuse every call from outside
   - Do the same for the HokieAI key, and copy the Endpoint URL that HokieAI shows for my API project
   - Give each program its own private copy at start with systemd `LoadCredential`. Never put a key in code or a chat
   - Let three pretend robots and the planner ask at once. Nobody should get error 429, which means too many calls
2. **Pick a model per job:** Give every candidate the same test, then choose one model for each job myself.
   - Make the nine small campus calls listed under the numbers before January 11
   - Write a small first test for each job, with questions, right answers and a score
   - Fill in the campus address on the page and list the campus models first, so nobody has to look them up
   - Write every candidate's score, cost and license into one table. Pick one model and press Test
   - Repeat the 3 fixed test steps at every session start. If they fail, the robots hold and the page shows "degraded"
3. **Decide and look:** Get one campus model to read the pictures and pick the robot's next step.
   - Start with `DeepSeek-V4.1-Flash-thinking-max` for the rover and the mule, and `DeepSeek-V4.1-Flash` for the drone
   - Write the prompt, send a made-up robot situation with two pictures, stream the answer and time it
   - Accept exactly one allowed step as the answer, and check it against the robot's limits in code
   - Show a step as slow after 90 seconds and cancel it after 3 minutes, counted on our own clock
   - If it stays silent, the robot's brain asks once more and then holds. No other model steps in
4. **The two judges:** Add two models that can say no but can never prove that something worked.
   - Write one yes or no question each for grasp, release, placing and done, like "Is the gripper holding a box?"
   - Send it with fresh pictures to d3-mini. After the first no the robot looks again, a second no blocks
   - Try d3-mini on 10 photos I label myself, 5 where it worked and 5 where it didn't
   - Ask GPT-6 Sol last, after the sensors and d3-mini, if anything speaks against "done". The drone lands before that
   - A yes or a missing answer never counts as proof. Only the sensors prove a step
5. **Readers for robot code:** Let one model read what's unclear in a robot's code and a second one check it.
   - Scan the code for passwords and keys with Betterleaks. Hide every value it finds before any model sees the code
   - Let DeepSeek-V4.1-Flash read one package at a time, but only the spots that Aarya's program marks as unclear
   - Drop every fact whose quote isn't on the lines it names. GLM-5.3 checks the rest. If they disagree, a person decides
   - Draft the robot's prompt from the checked facts only, and let a person approve it
   - Run it twice on the AgileX Bunker code, one of Aarya's three test robots, and compare the facts
6. **Vision models, later:** Only prepare these now, because the vision models come after the demo.
   - For the demo, plain filters find the red box, the landing pad and box shapes. Aryan writes those
   - Write a card each for OmDet-Turbo and SAM 2.1-small: what it can and can't claim. Gray pictures never prove a color
   - Keep Gemini off until the people in the lab have agreed. Test that a call without consent is refused
   - Write the code that turns Gemini's points into pixels. They come as y first, then x, from 0 to 1000
   - When we get to MapAnything, load its Apache weights. The default ones are non-commercial

## What comes out of it

- A Models page where every job we need now has one tested model
- Two judges that can only say no, with their questions and first scores
- Code readers that give a quote for every fact about a robot
- Cards and a consent lock for the vision models, ready for after the demo

## Links

- [Campus models and their limits](https://docs.arc.vt.edu/ai/011_llm_api_arc_vt_edu.html)
- [Make or check your campus key](https://llm.arc.vt.edu)
- [HokieAI](https://ai.vt.edu/tools/hokieai.html)
- [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai)
- [Pydantic AI](https://github.com/pydantic/pydantic-ai)
- [Betterleaks](https://github.com/betterleaks/betterleaks)
- [Notes on every model block](../../docs/notes/software/models.md)
- [What the page stores for each job](../../contracts/executive/model_slot.schema.json)
- [Rover example for the deciding model](../../contracts/executive/examples/model_call--rover-picks.json)
- [Card format for a vision filter](../../contracts/perception/filter_card.schema.json)
- [Setup guide](../../docs/setup.md)
- [How to get your stuff on GitHub](../../CONTRIBUTING.md)

## Numbers

| What | Value |
| --- | --- |
| Campus address | `https://llm-api.arc.vt.edu/api/v1` |
| Campus limit on calls | 20 at once for one person, 10 on one model, 4 on d3-mini |
| Our limit for each program | 4 at once, 2 on one model, 1 on d3-mini. Four programs share my key |
| The nine small calls, 1 to 5 | model list, speed, pictures, the same question again, a long answer |
| The nine small calls, 6 to 9 | a second turn, the other address, d3-mini, Pydantic AI |
| One answer | slow after 90 seconds, canceled after 3 minutes, up to 16,000 tokens, streamed |
| GLM-5.3 | waits up to 9 minutes in the campus queue, so give the code checker more than 3 minutes |
| d3-mini name | `decision.vllm-sr/d3-mini` |
| d3-mini request | up to 8 pictures and 8 MiB, sent to `/api/v1/systemone`. Four large photos fit |
| d3-mini score, 0 to 1 | no below 0.2, no objection from 0.7. Our guess until about 50 labeled photos per check |
| HokieAI allowance | about $15 a month for me, not confirmed. Chat and API share one limit |
| Campus computers closed | January 11 to 15, the models probably too. Plan no campus calls on those days |
| Full model test | about 540 items, 3 repeats each. It comes after my small first test |

## It's done when

- The Test button passes for the robot, judge, planner and Composer jobs, with the real services
- The page shows if a key is there, and a search of the repository finds no key
- A made-up robot situation with two pictures gives one allowed step, and the time it took is written down
- Ten labeled photos have a d3-mini score, and GPT-6 Sol answers one question with two pictures
- Two runs on the same robot code give the same facts, each with a quote that's really there

## Working with the others

- Quinlan's score table settles the planner job. Until then `DeepSeek-V4.1-Flash` stays in it
- Vivian's robot brain and Aarya's list of unclear spots: use the rover example and a short list I write by hand
- The big vision tests wait until our professor opens a project on the campus cluster

## Not part of this task

- Writing the 40 planner goals and the script that scores them. Quinlan does that
- Finding things in pictures without AI, that's Aryan. Reading robot code without AI, that's Aarya
- The loop around the model, the second try and the hold. Vivian writes the robot's brain
- A backup model. We don't have any. When a model fails, the robots hold and a person decides

This page is made from `site/data/tasks.json`. Change it there, then run `node site/tools/task-pages.mjs`.
