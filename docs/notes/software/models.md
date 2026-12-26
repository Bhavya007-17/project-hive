# Models: notes for every block

The website shows the flowchart, what to do and what is pending: https://bhavya007-17.github.io/project-hive/#software/models. This page keeps the details: how a block works, its rules, its numbers and what happens when it fails.

How sure a number is: **checked** (read in a data sheet or in the CAD), **worked out** (it follows from checked numbers), **guess** (replace it as soon as somebody knows better), **measure it** (nobody knows it yet).

**Built and tested** on 26 December 2026: the mission planner and the shared model client. The other blocks are open.

## Choose a model

### Test set for the planner

Every model that wants the planner job gets the same goals: easy ones, long ones, unclear ones and ones no robot can do. The marker checks each plan by code: is the format right, can the robots do it, does every step have a proof. The scores decide which model gets the job.

**Where it runs:** Runs on any laptop. The models answer from the campus.

**It is done when:** Every example goal has been marked by hand once, and the marker gives the same verdict.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai) | Can run the same test over many models and keep the logs | 0.3.298 | MIT | Python and the model keys | Write our test items and scorers, and one adapter per model for how it writes points. |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | Calls each candidate the same way as the real agent | v2.84.0 | MIT | Python on the Hive desktop | Reuse the agent's own model settings, so that the test and the robot behave the same. |

### How a model is tested and chosen

Every job has a slot: one address, one exact model name and one thinking level. A person fills it on the Models page of the app. Before that, candidates take the same test, made of pictures and situations like Hive's own. The free campus models take the whole test; paid models take a small part. At the start of every session, three fixed test steps check that the model still behaves the same. This short check is called the canary.

**Where it runs:** The test runs on the Hive desktop and calls ARC. Tests that need a graphics card run on ARC, not on the desktop or laptop.

**How it works**

1. List the candidates that fit the job: free campus models first.
2. Run the first nine small calls on ARC. They check speed, tool calls, pictures and the veto model.
3. Run the big test, about 540 items with three repeats. Count false "done" answers on their own line.
4. Run the vision filters on at least 40 real lab photos, some turned gray.
5. Rank the results and show them to the person, with cost and license.
6. The person sets the slot behind the gear icon and presses Test.
7. At each session start, the canary runs three fixed test steps and compares the answers.
8. If ARC swaps the model behind the same name and the canary passes, work goes on and the project lead is told.

**Rules**

- One model for each job. No chain and no backup.
- A person makes the choice; Hive never switches by itself.
- The app refuses a desktop graphics-card address for the agent and planner slots.
- Buy a paid model only if the free ones fall short.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Big test | about 540 items, 3 repeats each |  |
| Paid models, one round | \$50 to \$600 | worked out |
| Canary | 3 fixed test steps at session start |  |
| Photos for the vision filters | at least 40 |  |

**When something fails**

| If | Then |
| --- | --- |
| The canary fails, or the model name is gone | Robots hold, the app shows degraded, and a person picks what to do. |
| No campus model passes | Tell the project lead, with the scores and the price of the paid options. |
| ARC GPU access is still blocked | Run only the free API tests. The graphics-card tests wait. |

**It is done when:** Every slot holds one exact model name with a saved test result, and the Test button passes for each.

**Still open**

- The test items do not exist yet.
- ARC GPU tests wait until the project lead's professor opens a project on the cluster and adds the team.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai) | Can run the same test over many models and keep the logs | 0.3.298 | MIT | Python and the model keys | Write our test items and scorers, and one adapter per model for how it writes points. |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | Calls each candidate the same way as the real agent | v2.84.0 | MIT | Python on the Hive desktop | Reuse the agent's own model settings, so that the test and the robot behave the same. |

### Keys for the model services

A key is the secret text that lets Hive use a model service. ARC gives one key to one person, and sharing it is forbidden. So Hive uses the project lead's own key, from a private file on the desktop, and only while the project lead runs the session. ARC also limits how many calls one person may have running. Hive splits that number between the three robots and the planner, so that one busy robot cannot block the others.

**Where it runs:** The Hive desktop: a private file, plus a small limiter inside each program that calls a model.

**How it works**

1. The project lead makes a key at llm.arc.vt.edu, under Settings, Account, API keys.
2. The project lead saves it in \~/.config/hive/arc.env. Only the project lead's account may read the file.
3. When a Hive service starts, systemd (Linux's service manager) hands it a private copy with LoadCredential.
4. The service reads the copy and checks the key with one free call that lists the models.
5. Each caller gets at most 4 calls at once in all, and 2 on any one model.
6. The app shows only whether a key is present and works. It never shows the key or asks for it.
7. Tests that run during a mission use the same limits, so run them at another time.

**Rules**

- Never share the ARC key, never paste it into a chat, and never put it in the code.
- ARC refuses every call from outside the campus network. Off campus, connect the VT VPN first (checked 26 December 2026).
- Only the project lead runs sessions on the project lead's key.
- No spare key and no second account.
- One account has one key. Making a new key cancels the old one, so save it when it is shown.
- The Executive counts its own calls on each model, so it stays inside the shares.
- Only the project lead has administrator rights on the desktop, because anyone with those rights could read the key.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| ARC: calls in progress for one user | 20 | checked |
| ARC: calls at once on one model | 10 | checked |
| ARC: calls at once on the veto model | 4 | checked |
| Hive's share for each caller | 4 calls, 16 in all |  |
| Hive's share on one model | 2 for each caller, 8 in all |  |
| Hive's share on the veto model | 1 call for each caller, 4 in all | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The key is wrong (401) or switched off (403) | The app says so at the start and no mission begins. |
| ARC says too many calls (429) | The caller waits. If it happens often, lower the shares. |
| ARC is closed for maintenance | No missions on those days. The next ARC window is 11 to 15 January 2027. Another follows in late May or early June. |

**It is done when:** Every Hive service starts with the key from its private copy, the model list loads, and a test with all four callers busy gets no 429.

**Still open**

- Whether the ARC address itself needs the VPN from off campus. ARC's pages say so for coding tools; Hive has not tried it.
- No call has reached either model service yet. The project lead has both keys, so the test calls can run now.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| ARC LLM API | The free campus model service | page updated 2026-12-15 | Free for Virginia Tech users; personal key, no sharing | A Virginia Tech account, and the campus network or the VPN | Set the address, the shares and the 30-minute timeout in Hive's settings. |
| [systemd LoadCredential](https://github.com/systemd/systemd) | Hands the key to a service without putting it in the environment | the one that comes with Ubuntu 24.04 | LGPL-2.1 or later, with some GPL-2.0 parts; it does not affect Hive's code | Ubuntu | Add a LoadCredential line for arc_key to each Hive service file, and read the file in \$CREDENTIALS_DIRECTORY. |
| [Python asyncio](https://github.com/python/cpython) | Counts the calls that are running, so that nobody passes the share | part of Python 3.12, which Ubuntu 24.04 ships | PSF-2.0 | Python on the Hive desktop | In each program, make one semaphore of 4 for all calls and one of 2 for each model. |

### One model per job, limits in code

Each job has one slot, and each slot holds one model. Every Hive program calls its models through the same client, so the limits hold everywhere.

**Where it runs:** `hive_common/model_slots.py` and `hive_common/models.py`, used by the Executive, the agents and the Composer. The Models page of the app shows the slots.

**Rules**

- A new model gets a slot only after three short test calls.
- One program has at most 4 calls in progress, 2 on one model and 1 on the veto model.
- No second model stands behind a slot. When a model stays silent, the mission is suspended.
- The app shows only whether a key is there.

**Tried with a real service:** the three test calls passed on 26 December 2026 with `gpt-oss-120b` on Groq. ARC has not been called yet.

## Plan and decide

### Mission planner

The Executive has its own model slot, separate from the robots. This model reads the operator's goal and the list of what each robot can do, and returns a plan as JSON (structured text that a program can check). Program code then checks every step. It also suggests an answer when a robot asks a question, but only when nothing in the choice is irreversible. DeepSeek-V4.1-Flash fills the slot to start with. It takes the same test as two other free ARC models, and a better one replaces it.

**Where it runs:** The model runs on ARC's servers. The Executive that calls it runs on the Hive desktop.

**How it works**

1. The Executive builds the prompt: the goal, the robot cards, the known objects and the allowed task types.
2. It sends the prompt to the model in the planner slot, at low randomness (temperature 0.2).
3. It asks for JSON that follows a fixed schema. If ARC refuses that option, it asks for plain JSON and checks it in code.
4. Program code checks the plan. If it is wrong, the errors go back to the model once for a repair.
5. A valid plan goes to the person for approval.
6. During the mission, the same model may suggest a harmless choice when a robot asks for help.
7. If the model gives no answer for 3 minutes, the mission is suspended and the person decides.

**Rules**

- One model in the slot. The built failover to other models must go.
- The model proposes; code checks and a person approves.
- It never answers a question where a choice is irreversible. A person does.
- Picked to fill a gap: DeepSeek-V4.1-Flash plans, at its normal high thinking level, until the test shows a better one. GLM-5.3 can wait up to 9 minutes in ARC's queue, but a planner that is silent for 3 minutes suspends the mission. gpt-oss-120b scored 0.002 on the published tool-use test.
- Picked to fill a gap: the planner's answer is streamed, with room for 16,000 tokens, thinking included, as for the robots' model. The built 3,072 tokens and 60 s leave no room for thinking.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Temperature | 0.2 | checked |
| Answer size limit in the built code | 3,072 tokens | checked |
| First test | 4 commands, 5 runs each, 20 calls for each model |  |
| Pass mark | about 90% correct plans | guess |
| Cost | free on ARC | checked |
| Time limit for one call in the built code | 60 s | checked |
| Prompt limit in the built code | 9,216 of 12,288 tokens, sized for a small model | checked |
| Full command test | 40 to 60 commands |  |
| Answer size limit to start with | 16,000 tokens, streamed | worked out |
| Prompt limit to start with | 32,000 tokens; the model reads up to 1 million | guess |

**When something fails**

| If | Then |
| --- | --- |
| The plan breaks a rule | Send the exact errors back once. If the repair also fails, show the person what is wrong. |
| The model is silent for 3 minutes | Suspend the mission. The robots hold. |
| ARC refuses the fixed JSON format | Ask for plain JSON and let the checker reject bad plans. |
| The prompt is longer than the limit set for this model | Set the limit for each model. The built limit cannot hold cards for four robots. |

**It is done when:** DeepSeek-V4.1-Flash passes the planner test on ARC, or a better one of the three takes its place. The project lead confirms the slot.

**Still open**

- The planner test on ARC still has to confirm the pick: 4 commands, 5 runs each, 20 calls for each model. The project lead has the key.
- The later tests wait for the goal format and the 40 to 60 test commands.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [gpt-oss-120b](https://github.com/openai/gpt-oss) | Also takes the planner test | on ARC with 128k context | Apache-2.0 | Nothing local. ARC hosts it. | Set the prompt size limit for this model. |
| GLM-5.3 | Also takes the planner test | on ARC with 128k context | Custom GLM-5.3 license, flagged | Nothing local. ARC hosts it. | Allow for its queue: ARC lets a call wait up to 9 minutes. |
| DeepSeek-V4.1-Flash | Fills the planner slot | checkpoint 1214, on ARC since 2026-12-15 | MIT (open weights) | Runs on Virginia Tech's ARC servers. Far too big for the Hive desktop. | Add it as a template in the built model settings, and record the thinking level with each plan. |
| [HTTPX](https://github.com/encode/httpx) | Sends the call from the Executive | 0.29.0 | BSD-3-Clause | Python on the Hive desktop | Point it at the ARC address and stream the answer. Hive's own clock ends the call after 3 minutes. |

**Tried with a real model:** on 26 December 2026, `gpt-oss-120b` on Groq, one run for each of five goals. Three plans passed the plan check, two of them after the one allowed repair. One goal without the right box got a question back, and one goal no robot can do was refused. The two whole delivery plans used a shorter answer form, because the free key had no room for the full one. The campus model DeepSeek-V4.1-Flash has not been tried.

### Decide and look

This is the main brain model of every robot agent. At each step it gets the robot's goal, its state and its pictures, and answers with one tool call, such as drive or look. Hive uses DeepSeek-V4.1-Flash, an open model that Virginia Tech hosts on campus through the ARC LLM API (ARC is the university's computing center). It is free to use. The same model does both jobs, deciding and looking, so there is one model to test and one to watch.

**Where it runs:** The model runs on ARC's servers. The code that calls it runs on the Hive desktop. No agent model runs on the desktop's RTX 3060.

**How it works**

1. The robot's agent runtime builds the request. The part that never changes comes first, so that ARC can reuse it from its cache.
2. The newest snapshot and pictures go in the last message. No clock or counter goes in the fixed part.
3. Pydantic AI, the library that runs the agent loop, sends it to ARC in OpenAI format and streams the answer.
4. The model thinks first, then returns one tool call, or a short text if it needs to ask or report.
5. The runtime keeps the model's reasoning text and sends it back with the next turn, as DeepSeek's own service requires. Whether ARC needs it too is part of the first test.
6. Hive's own clock starts when the request is sent. After 90 seconds the app shows the step as slow.
7. If the complete answer is not there after 3 minutes, thinking included, Hive cancels the call and asks once more with a fresh snapshot. If that also fails, the robot holds and Hive reports degraded.

**Rules**

- No backup model. If this one fails, the robot holds and a person decides.
- No agent model on the RTX 3060; that card is for perception.
- Every answer is a proposal. Code checks it against the robot's limits before anything moves.
- A person can watch and stop the robot whenever this model drives it.
- Count the 3 minutes on Hive's own clock. A network read timeout never fires while words keep trickling in.
- Picked to fill a gap: start with max thinking for the rover and the mule (DeepSeek-V4.1-Flash-thinking-max) and with high for the drone (the plain name DeepSeek-V4.1-Flash).

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Time per step | about 30 to 60 s, up to 3 min | worked out |
| First answer word, high thinking | 19.67 s on DeepSeek's own service |  |
| Tool-use test, highest thinking | 0.734 |  |
| Output cap for one stream | 16,000 tokens |  |
| Cost | free on ARC | checked |
| Context size | 1 million tokens | checked |
| Model calls in one mission | about 25, 38 or 67 (good, typical, bad run) | guess |

**When something fails**

| If | Then |
| --- | --- |
| No complete answer after 3 minutes | Ask once more with a fresh snapshot, then hold the robot and show degraded. The drone lands at its own 2-minute limit. |
| ARC answers 429 (too many calls) | Wait and send again within the retry count. Hive's own shares should prevent it. |
| The model name is gone from ARC's list | Hold every robot and tell the person. Do not switch models. |
| The model thinks until its 16,000 tokens run out and returns no tool call | Nothing moves on that step. If the first tests show this, change the thinking level or the token limit. |

**It is done when:** Timed calls on ARC return valid tool calls for a real snapshot with two pictures, and the slowest calls are compared with the drone's 2-minute limit.

**Still open**

- How fast ARC really answers. The timed tests may change the thinking levels.
- How well it points and counts in monochrome pictures. Nothing is published.
- Whether 16,000 tokens are enough. DeepSeek's own model page advises far more.
- Whether ARC accepts Hive's exact tool format together with pictures. ARC does not document it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| DeepSeek-V4.1-Flash | Decides each step and reads the pictures | checkpoint 1214, on ARC since 2026-12-15 | MIT (open weights) | Runs on Virginia Tech's ARC servers. Far too big for the Hive desktop. | Set the exact model name in the slot. Stream every call, set max_tokens to 16,000, and leave tool choice on auto while the model thinks. |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | Runs the call, the tools and the typed answers | v2.84.0 | MIT | Python on the Hive desktop | Use its OpenAI-compatible provider with the ARC address. Turn on sending back reasoning_content for DeepSeek. Turn off the client library's own retries, so that Hive counts them. |
| [OpenAI Python SDK](https://github.com/openai/openai-python) | The client that Pydantic AI uses under the hood | 3.76.1 | Apache-2.0 | Python on the Hive desktop | Set the base address to ARC, max_retries to 0 and the timeout to 30 minutes, as ARC advises. |
| [Python asyncio](https://github.com/python/cpython) | Enforces the 3-minute limit on Hive's own clock | part of Python 3.12, which Ubuntu 24.04 ships | PSF-2.0 | Python on the Hive desktop | Wrap each model call in asyncio.timeout(180), and show slow at 90 seconds. |

## Check the work

### Veto judge

Before Hive believes that a grasp, a release, a placing or a finished task worked, a small second model looks at the pictures and answers a yes-or-no question. It can only block a claim. It can never prove one: the proof comes from sensors. Hive uses d3-mini, an open 4.5-billion-parameter model on ARC. It answers in under a second and returns a number from 0 to 1 instead of text.

**Where it runs:** The model runs on ARC's servers. The calling code runs in each robot's agent runtime on the Hive desktop.

**How it works**

1. At a grasp, a release, a placing or a done claim, the runtime takes fresh pictures.
2. It writes one plain yes-or-no question for that check, such as "Is the gripper holding a box?".
3. It posts the question and pictures to ARC's decision address, /api/v1/systemone. This is not the chat address.
4. The model returns a number for yes, from 0 to 1.
5. High means no objection. A middle value means unsure, so the agent looks again. Low means no.
6. Until about 50 of our own labeled frames have set the cutoffs for a check, the first no only makes the agent look again. A second no on a fresh view is a veto.
7. The runtime logs the question, pictures, number and cutoff.

**Rules**

- It may only veto. It never turns an unproven claim into a proven one.
- Picked to fill a gap: no answer counts as unproven, not as a yes, because this model may only veto.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Real-scene question score | RealWorldQA 57.3, from the maker |  |
| Fine picture score | BLINK 53.4, from the maker |  |
| Missions hit by a wrong no | 57%, if each of 8 checks is wrong 10% of the time | worked out |
| Calls at once on this address | 4 for one user | checked |
| Size limits | 8 pictures and 8 MiB in one request | checked |

**When something fails**

| If | Then |
| --- | --- |
| The queue is full (429, or 503 after 30 s of waiting) | Wait the time ARC gives, then ask again. If no answer comes, the claim stays unproven. |
| ARC answers 502 (that copy of the model is down) | Send the same question again. If no answer comes, the claim stays unproven. |
| The request is too big (413) or has more than 8 pictures (500) | Hive's client must refuse it before sending. Send fewer or smaller pictures. |
| It says no while the sensors say yes | Look again from a fresh view. A second no is a veto, and the agent retries or reports. |

**It is done when:** On about 50 labeled frames per check, the numbers for real successes and real failures separate clearly, and the cutoffs are saved with the slot.

**Still open**

- The cutoffs. Its numbers are not calibrated for our cameras.
- Whether it can judge robot success at all. Only the maker's general picture scores exist.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [d3-mini](https://github.com/vllm-project/semantic-router) | Answers the yes-or-no question about the pictures | 4.54B parameters, card updated 2026-10-30 | Apache-2.0 | Nothing local. ARC hosts it. | Write one question per check, and set two cutoffs per check from our own labeled frames. |
| [HTTPX](https://github.com/encode/httpx) | Sends the request, because this is not a chat call | 0.29.0 | BSD-3-Clause | Python on the Hive desktop | Write a small client for the decision address. Read retry_after_s when ARC says the queue is full. |

### Judge at done

When an agent says its whole task is done, one more model checks the evidence. It comes from a different maker than the deciding model, so the two are less likely to share a blind spot. Hive uses GPT-6 Sol from OpenAI, reached through HokieAI, Virginia Tech's own gateway to closed models. Like the veto judge, it can only say no. The sensors still give the proof.

**Where it runs:** OpenAI's model behind Virginia Tech's HokieAI service. The calling code runs on the Hive desktop.

**How it works**

1. The agent claims that the task is done.
2. The sensor checks and the small veto judge run first. This model comes last.
3. The runtime gathers the goal, the before and after pictures and the sensor facts.
4. For the drone, this happens after it has landed, because the whole chain takes longer than its 2-minute hover.
5. It asks GPT-6 Sol whether anything in the evidence contradicts done.
6. A no sends the agent back to look again. No objection lets the sensor proof stand.
7. The runtime logs the answer and what it cost.

**Rules**

- It must come from a different maker than the deciding model.
- It may only veto.
- It runs only at done, not at every step.
- Chat use and Hive's calls draw on the same monthly limit of that person.
- It runs only after the sensor checks passed and the first judge did not object, because it can only say no. It sees the goal, the pictures and the sensor facts, not the agent's own reasoning.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| HokieAI allowance | about \$15 a month for each user |  |
| Time for the full chain of checks | about 170 s | worked out |
| HokieAI limit resets | on the first day of each month; chat and API share it | checked |
| GPT-6 Sol takes pictures | yes, at OpenAI itself | checked |

**When something fails**

| If | Then |
| --- | --- |
| The monthly limit is used up | The check cannot run, so done stays unproven. The app says why and a person decides. |
| HokieAI does not accept pictures | Tell the project lead. The job then needs another model; Hive does not switch by itself. |

**It is done when:** One real call through HokieAI takes two pictures and returns a clean yes, no or unsure.

**Still open**

- HokieAI does not publish its request format, its prices, or whether its API takes pictures. The first real call shows it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| GPT-6 Sol through HokieAI | Second look at a done claim, from another maker | listed in the model table of 2026-10-29 | Closed model; allowed because it is behind an API | A Virginia Tech account, the required training and an approved access request | Write the judge question and a yes, no or unsure answer format. The address is the Endpoint URL that HokieAI shows for the API project. |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | Sends the question and checks the answer format | v2.84.0 | MIT | Python on the Hive desktop | Add a second provider entry for HokieAI. Its request format is not published, so check it on the first call. |

## See and read

### Always-loaded vision filters

These filters stay ready on the Hive desktop. OmDet-Turbo finds objects from words, such as "box", and draws a rectangle. It runs on the drone's color key frames, about once a second. SAM 2.1-small turns a rectangle into the object's exact outline when an outline is needed. Simple filters without AI run on the processor: a color test for red, an edge finder, plane and box finders for 3D points, and filters for the LiDARs. Every filter has a card that says what it can and cannot claim.

**Where it runs:** The Hive desktop: the two models on the RTX 3060, the simple filters on the processor.

**How it works**

1. At start, the filter server checks every filter card, then loads OmDet-Turbo and SAM 2.1-small once and keeps them loaded.
2. A key frame arrives from the moving robot, with its camera name and capture time.
3. On the drone's color frames, OmDet-Turbo looks for "box" and the red test looks for red pixels.
4. On LiDAR scans, a filter separates the floor from the objects standing on it.
5. When an outline is needed, SAM 2.1-small turns the rectangle into one. The red test then counts red pixels inside it.
6. The plane, box, edge and picture-matching filters run only when a question needs them.
7. Each result leaves with the filter name, its version, the frame time and a score.

**Rules**

- A monochrome camera can never claim a color.
- Only perception models use the RTX 3060.
- A filter without a valid card does not load.
- A low score cutoff may suggest an object; only a high one may support a proof.
- No result counts as proof until the filter is calibrated for that word, that camera and those model weights.
- The first demo needs neither of the two AI models. Plain filters find red, the landing pad and box-sized pieces.
- Every model test runs on the campus cluster, with one exception: the speed of the two small models is timed once on the desktop's RTX 3060, because the cluster cannot show it.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| OmDet-Turbo, one picture | 58 ms on the project lead's laptop card |  |
| SAM 2.1-small, one box | 133 ms on the laptop card |  |
| SAM 2.1-small, 12 boxes | 178 ms on the laptop card |  |
| Graphics memory for the core set | 2.6 to 3.0 GiB, added up from separate runs | worked out |
| One key frame with 12 boxes, RTX 3060 | 0.24 to 0.35 s | guess |
| Boxes found in made-up pictures | 7 of 36 by OmDet-Turbo, at a cutoff of 0.3 |  |
| When graphics memory runs out, unload | on-demand models first, longest unused first; never the two core models | worked out |

**When something fails**

| If | Then |
| --- | --- |
| The graphics card runs out of memory | Unload the heavier filters first. The two core models stay loaded. |
| OmDet-Turbo misses boxes in real photos | Compare it with LLMDet tiny on the same photos. A person picks the winner. |
| A filter has no calibration for this camera and word | Its result may only suggest where to look. It cannot prove anything. |

**It is done when:** On at least 40 real lab photos the pair finds and outlines the boxes, and one key frame stays within the time budget on the RTX 3060.

**Still open**

- OmDet-Turbo found only 7 of 36 boxes in made-up pictures. Real photos must confirm or replace it.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| [OmDet-Turbo Swin-T](https://github.com/om-ai-lab/OmDet) | Finds objects from words | 115.4M parameters | Apache-2.0 | About 0.8 GB of graphics memory | Set our word list and score cutoffs from real lab photos. |
| [SAM 2.1-small](https://github.com/facebookresearch/sam2) | Outlines each found object | 46.1M parameters | Apache-2.0 | About 1.2 GB of graphics memory | Use single-picture mode only, and feed it the rectangles from OmDet-Turbo. |
| [Transformers](https://github.com/huggingface/transformers) | Loads and runs both models | v5.27.1 | Apache-2.0 | PyTorch and the NVIDIA driver | Wrap both models in one filter server, with one queue for the graphics card. |
| [PyTorch](https://github.com/pytorch/pytorch) | Runs the models on the graphics card | v2.16.0 | BSD-style | NVIDIA driver and CUDA; free to use, but not open source, flagged | Nothing in its code. Load the models in half precision if memory gets tight. |
| [OpenCV: red color test and Canny edges](https://github.com/opencv/opencv) | Counts red pixels and finds edges without AI | 5.1.0; Ubuntu 24.04 ships 4.6.0 | Apache-2.0 | Processor only | Set the red range from pictures of our own red box under the lab lights. In a Python environment, create it with --system-site-packages so that it sees this package. |
| [Open3D: plane and box finders](https://github.com/isl-org/Open3D) | Finds flat faces and box shapes in 3D points | 0.20.0 | MIT | Processor only | Write find_plane and find_box on top of it, with the box sizes measured, not typed in. |
| [Patchwork++](https://github.com/url-kaist/patchwork-plusplus) | Separates floor points from the rover LiDAR's other points | pypatchworkpp 1.4.1 | BSD-2-Clause | Processor only | Set the sensor height from calibration. |
| [laser_segmentation](https://github.com/ajtudela/laser_segmentation) | Splits the mule's flat LiDAR scan into objects | 3.0.4 for Jazzy | Apache-2.0 | ROS 2 Jazzy | Set its topic names and the gap that separates two objects. |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | Checks each filter's card | 4.26.0 | MIT | Python | Write the card schema: inputs, outputs, claims allowed, license and measured speed. |
| [PCL (Point Cloud Library)](https://github.com/PointCloudLibrary/pcl) | Groups 3D points and fits planes | 1.14.0 on Ubuntu 24.04 | BSD-3-Clause | Processor only | Set the group distance and the size limits from measured boxes. |
| [net:cal](https://github.com/EFS-OpenSource/calibration-framework) | Turns raw scores into calibrated ones | 1.4.0 on PyPI | Apache-2.0 | Python and labeled pictures | Fit one record for each filter, word, camera and set of weights. |

### On-demand vision models

Some questions are too hard for the always-loaded filters, such as "which of these stacked boxes is the second from the left?". For those, Hive calls a bigger model once. Gemini Robotics-ER 2, Google's model for robots, points at things in a picture. It stays off until a person records consent, because lab pictures then go to Google. LocateAnything-3B finds objects from a phrase, and MapAnything builds a 3D shape from several pictures. Both wait for tests on ARC, which decide where they can run.

**Where it runs:** Gemini runs at Google. ARC tests decide whether LocateAnything-3B and MapAnything fit on the RTX 3060 beside the other filters or run on ARC. The calling code runs on the Hive desktop.

**How it works**

1. A robot or the Executive asks a question that the always-loaded filters could not answer.
2. The filter server checks that the model is switched on. Gemini also needs consent on record: who gave it and when.
3. While Gemini is on, the app shows a banner saying that lab pictures go to Google.
4. It sends one picture and one question, and asks for points, not rectangles.
5. Gemini answers with points as \[y, x\] on a scale of 0 to 1000. The server turns them into pixels.
6. SAM 2.1-small turns each point into an outline, and the normal checks run on it.
7. The result is stored as one observation with the model's name. A monochrome picture still cannot prove a color.

**Rules**

- No picture goes to Google before consent is recorded.
- Do not use Gemini for anything safety-critical; Google's terms forbid it.
- No big model on the project lead's laptop.
- An answer from these models is a suggestion. It never proves anything by itself.
- The large models are not part of the first demo.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Gemini, one question | 2.4 to 4.2 s |  |
| Gemini on the box-stack test | 30 of 30 right |  |
| Gemini calls that failed | 9 of 48, counted with Gemini Flash; 8 were quota errors |  |
| Gemini price until 2026-12-31 | \$1 in and \$5 out per million tokens | checked |
| Gemini price from 2027-01-01 | \$2 in and \$10 out per million tokens | checked |
| Campus model takes over at | 28 of 30 counts, 9 of 10 color views, no red claim in gray |  |

**When something fails**

| If | Then |
| --- | --- |
| Consent is not recorded | The call is refused and the app says why. |
| Gemini returns an error or nothing | The question stays unanswered. The robot looks again from another place. |
| ARC graphics cards are not available | LocateAnything-3B and MapAnything stay off. |

**It is done when:** One recorded picture gives a correct point in the shared map, and a call without consent is refused.

**Still open**

- Whether the campus model can replace Gemini. The test has not run.
- ARC GPU access waits until the project lead's professor opens a project on the cluster and adds the team.
- Whether LocateAnything-3B and MapAnything fit on the RTX 3060 beside the other filters.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| Gemini Robotics-ER 2 | Points at the thing asked for | gemini-robotics-er-2-preview | Closed model; allowed because it is behind an API. Preview. | A paid Google API key | Turn its \[y, x\] points into pixels, and block every call until consent is recorded. |
| [Google Gen AI SDK](https://github.com/googleapis/python-genai) | Calls Gemini | v3.12.0 | Apache-2.0 | Python and the Google key | Wrap it as one filter with a card, like the others. |
| [LocateAnything-3B](https://github.com/NVlabs/Eagle) | Finds an object from a longer phrase | 3.83B parameters | NVIDIA non-commercial; language part under the Qwen Research License. Flagged. | 7.13 GiB for the weights alone. Never on the project lead's laptop: it crashed it twice. | Run its code as it is. Add only a thin wrapper and a card. |
| [MapAnything (Apache version)](https://github.com/facebookresearch/map-anything) | Builds a 3D shape from several pictures | v1.1.3 | Apache-2.0 | 6.18 GiB of graphics memory for 10 pictures, measured on the laptop | Load the Apache weights, not the default ones, which are non-commercial. Do not install the \[all\] extras. |
| DeepSeek-V4.1-Flash | First campus candidate to replace Gemini | checkpoint 1214, on ARC since 2026-12-15 | MIT (open weights) | Runs on Virginia Tech's ARC servers. Far too big for the Hive desktop. | Run the same pointing and counting test. It takes over only if it passes. |

### Code readers in the Composer

The Composer turns a robot's code into a description of the robot. Programs read all they can first. Models only fill the gaps. There are three slots: a reader that proposes facts with quotes from the code, a checker from a different maker that must agree, and a writer that drafts the text telling the robot's agent about its body. All three run free on campus: DeepSeek-V4.1-Flash reads and writes, GLM-5.3 checks. Both must first pass a test on real robot code.

**Where it runs:** The Composer runs on the Hive desktop. All three models run on campus (ARC).

**How it works**

1. A program sorts every package into the robot's own, released, copied-in or unknown. Parsers then read the code and list what they could not resolve.
2. A secret scan runs before any model sees the code, and secret-looking fields are blanked.
3. The reader model gets one package at a time, read-only, and proposes facts. Each fact carries a quote and its place in the code.
4. A program checks that the quote is really on those lines.
5. The checker model, from another maker, reads the same place and agrees or disagrees.
6. If they disagree, a person decides.
7. The writer model drafts the body prompt from the checked facts. A person approves the facts and the prompt in the same review.
8. Every call is saved. A second run is compared with the first, and a person settles the differences.

**Rules**

- The reader and the checker come from different makers.
- A fact without a quote that a program can find is dropped.
- A person approves every fact and the body prompt before the robot goes live.
- Repeatable results come from fixed model names, saved calls, a fixed answer format and two compared runs, not from a temperature setting.
- Picked to fill a gap: DeepSeek-V4.1-Flash reads because it makes many small calls and has no long queue. GLM-5.3 checks because it is strong at code and makes one call per fact.

**Numbers**

| What | Value | How sure |
| --- | --- | --- |
| Price of the model calls | 0 dollars; ARC is free for VT users | checked |
| Text one call can hold | 1 million tokens for DeepSeek-V4.1-Flash, 128,000 for GLM-5.3 | checked |
| DeepSeek-V4.1-Flash on Terminal-Bench 4.1 (work in a computer terminal) | 61.1 |  |
| GLM-5.3 on Terminal Bench 2.1 (an older, different edition) | 88.2 |  |
| GLM-5.3 on DeepSWE v1.1 (repairs in real code) | 66.9 |  |

**When something fails**

| If | Then |
| --- | --- |
| The two models disagree | The fact stays a proposal and a person decides. |
| The code holds a password or key | Its value is hidden before any model sees the code, and the review shows where. |
| One of the two models fails the test on real robot code | The person picks another model for that slot. The reader and the checker still come from different makers. |

**It is done when:** Two runs on the same robot code give the same facts, and every fact has a quote that the checker program finds.

**Still open**

- The test on real robot code has not run yet.

**Code and tools**

| Name | For | Version | License | Needs | What we change |
| --- | --- | --- | --- | --- | --- |
| DeepSeek-V4.1-Flash | Reader of the code and writer of the body prompt | checkpoint 1214, on ARC since 2026-12-15 | MIT (open weights) | Runs on Virginia Tech's ARC servers. Far too big for the Hive desktop. | Pin the exact name, and compare two runs before trusting a result. |
| GLM-5.3 | Checker, from another maker | on ARC with 128k context | Custom GLM-5.3 license, close to MIT (flag). Its extra review is only for firms with over \$10 billion in revenue that sell models. | Runs on Virginia Tech's ARC servers. Far too big for the Hive desktop. | Give it the question and the code around the quote. Allow for its queue of up to 9 minutes. |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai) | Runs the bounded, read-only reading agent; the robots' agents use the same library | v2.84.0 | MIT | Python on the Hive desktop | Allow only list, read and search tools, one package per run, with a limit on turns. |
| [Tree-sitter](https://github.com/tree-sitter/tree-sitter) | Parses code first, so that models read less | v0.27.3; the Python package is 0.27.0 | MIT | Nothing special | Write the queries that find topics, parameters and limits in robot code. |
| [rosdep and rosdistro](https://github.com/ros-infrastructure/rosdep) | Tells released ROS packages from the robot's own code |  | BSD-3-Clause | Ubuntu with the ROS package source | Write the lookup that compares package names and versions with the Jazzy list. |
| [Betterleaks](https://github.com/betterleaks/betterleaks) | Finds passwords and keys before any model reads the code | 2.0.3 | MIT | Processor only | Add rules for Wi-Fi keys in robot settings files, and hide every value it finds. |
| [ast-grep](https://github.com/ast-grep/ast-grep) | Finds code patterns, on top of Tree-sitter | 0.51.4 | MIT | Processor only | Write the search patterns for topics, parameters and limits. |
