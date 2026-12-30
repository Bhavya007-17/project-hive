# Tests, judges and code readers for the AI models

The programs that find out which AI model fits which job, and the questions that Hive asks them. The page where a person picks a model is in `../executive` and `../app`.

| File | What it does |
|---|---|
| `candidates.json` | Every candidate for every job: address, score, cost, license. A score stands only there when somebody measured it, and `test` names the test |
| `hive_models/nine_calls.py` | The nine small campus calls: model list, speed, pictures, asking again, a long answer, a second turn, the other address, d3-mini, Pydantic AI |
| `hive_models/score_models.py`, `first_questions.py` | The first test for each job, with right answers and a score. It fills `candidates.json` |
| `hive_models/plan_goals.py` | Asks the planner for plans, with the Executive's own prompt and plan check, and tells what each plan does with the box |
| `hive_models/decide.py`, `look.py` | The question for the robot's next step, and the check that the answer is exactly one allowed step |
| `hive_models/judges.py`, `score_photos.py` | The two judges that can only say no, and the scores of d3-mini on labeled photos |
| `hive_models/clean_copy.py`, `code_readers.py`, `body_prompt.py`, `read_robot.py` | Robot code without its secrets, two models that read it, a program that checks every quote, and the draft of the robot's prompt |
| `hive_models/points.py` | Gemini's points, turned into pixels |
| `hive_models/start_check.py` | What a robot's brain does before it works: is each model still listed, and does it pass its three fixed steps |
| `hive_models/pretend_campus.py`, `right_answers.py` | A pretend campus service for the tests. It counts calls and refuses what the real one refuses. The second file lets it pass the fixed steps |
| `filters/` | Cards for OmDet-Turbo and SAM 2.1-small. No program loads them before the demo |

## How to call it

### For the robots' brain

One robot, from its start to the last judge. A test runs this block against a pretend campus, so it cannot go stale. The words, names and pictures come from your robot; the ones here are made up.

```python
import os
from pathlib import Path

from hive_common.model_services import CAMPUS_URL, hokieai_url
from hive_common.model_slots import Keys, SlotReader
from hive_common.models import ModelClient

from hive_models import look
from hive_models.decide import Situation, decide
from hive_models.judges import NO_OBJECTION, Veto, after_ruling, judge_done
from hive_models.pictures import Picture, file_url
from hive_models.start_check import check_models


def connect(robot_id, slots_file):
    """The client: one for the whole program, with the robot's id as its name. `await client.aclose()` at the end."""
    keys = Keys.load(Path(os.environ["CREDENTIALS_DIRECTORY"]), {"arc": CAMPUS_URL, "hokieai": hokieai_url(Path.home())})
    slots = SlotReader(slots_file)
    return ModelClient(robot_id, slots, keys), slots, keys


async def brain(client, slots, keys, package, calls_file, photo, goal, proof, before, after):
    # At the start. The checks go into the heartbeat as `model_checks`. A reason to hold means: hold and report "degraded".
    robot_id = package["robot_id"]
    start = await check_models(client, slots, keys, robot_id)
    if start.hold:
        return start.hold

    # One situation. `names` are the only things a step may name.
    now = Situation(
        text="TASK: Grip the box and hold it.\nGRIPPER: open. [arm state, 0.1 s old]\n"
             "BOX_17: x 2.412 m, y -0.631 m, turn 0.30 rad. [wrist camera, 0.3 s old, o721]",
        names=("box_17", "mule-01/deck"),
        pictures=(Picture(file_url(photo), "wrist camera, GRAY, looks straight down. [0.3 s old, o721]", "o721"),),
        attempt_id=proof["attempt_id"], step=4)

    # One step. Without one, `reason` says why. Asking a second time and holding are the job of your program.
    decided = await decide(client, package, now, calls_file)
    if decided.step is None:
        return decided.reason
    print(decided.step.tool, decided.step.args, decided.step.caps)

    # One look. `read_look` raises look.NoLook when there is no answer. The model may also say "cannot_tell".
    ask = look.question("Is anything under the gripper?", ("yes", "no"), now.pictures, robot_id, calls_file)
    print(look.read_look(await client.ask(ask), ask))

    # The veto after a grasp. After "look_again", call `look` once more on the same Veto with a fresh picture.
    grasp = Veto(client, "grasp", robot_id=robot_id, attempt_id=now.attempt_id, calls_file=calls_file, thing="a box")
    print((await grasp.look(now.pictures, now.step)).outcome)

    # At done: the sensors have proved it, then the veto, then the done judge. Neither can prove anything, only object.
    done = Veto(client, "done", goal, robot_id, proof["attempt_id"], calls_file)
    ruling = await done.look(after)
    if ruling.outcome == NO_OBJECTION:
        ruling = await judge_done(client, goal, proof, ruling, before, after, in_the_air=False, calls_file=calls_file)
    return after_ruling(proof, ruling)
```

- `slots_file` is `/var/hive/model-slots.json`. The Executive writes it when a person picks a model, and the client reads it again after every change.
- Only skills with the state `tested` are offered to the model, beside `look_again`, `unsure` and `claim_done`. In the three example packages in `contracts/package/examples/` no skill is `tested`, so with them the model can pick only those three.
- `thing` and `place` are your words, such as "a box" and "the robot's flat deck". `grasp` needs the thing, `placing` needs both, `release` and `done` take neither. The first scores were measured with these two.
- systemd gives your program its own private copy of the keys. These two lines go into the `[Service]` part of its unit, as in `../executive/systemd/hive-executive.service`:

```ini
LoadCredential=arc:%h/.config/hive/arc.env
LoadCredential=hokieai:%h/.config/hive/hokieai.env
```

### For the code reader: the list of unclear spots

`read_robot --spots FILE` takes one JSON file. `read_spots` in `code_readers.py` checks it and stops at the first thing that is wrong. The whole list for the AgileX Bunker is `hive_models/spots/bunker.json`.

```json
{
  "robot": "AgileX Bunker",
  "repository": "https://github.com/agilexrobotics/bunker_ros2",
  "commit": "f24f722b245eb1d2572c47d091fc847d9fd68cf4",
  "known": [{"id": "cmd_vel.topic", "value": "/cmd_vel"}],
  "spots": [
    {
      "id": "odom.stream_rate",
      "package": "bunker_base",
      "type": "number",
      "files": ["bunker_base/src/bunker_base_ros.cpp"],
      "question": "How many times per second does the node publish the odometry of the real robot?"
    }
  ]
}
```

| Field | What stands in it |
|---|---|
| `robot` | The name of the robot, for the report |
| `repository`, `commit` | Where the code is, and the full 40 signs of the commit |
| `known` | What your program settled already, as `id` and `value`. The models see it. May be empty, but has to be there |
| `spots` | At least one spot. Every field below is needed |
| `id` | The id of the fact: small letters, digits and `_`, with dots between the words. The last word is one of the list `fact_kind` in `contracts/package/lists.json`. No id stands there twice |
| `package` | The ROS package. All spots of one package go into one question |
| `type` | `text`, `number` or `yes_no` |
| `files` | At least one file to read, as a path from the top of the repository. The files of one package may have 300,000 characters together |
| `question` | One question in plain words. For a number the program adds the unit of the `fact_kind` |

Two models that agree give a fact the status `confirmed`: a real source, and none that disagrees. It still goes into the package that a person approves.

## Rules

- No row of `candidates.json` is picked by a program. A person picks on the Models page.
- A yes or a missing answer of a judge never proves a step. Only the sensors do.
- A drawn picture is named as made up, also next to its score.
- There is no backup model. A call without an answer is reported as one.
- A key is read only from the folder in `$CREDENTIALS_DIRECTORY`. It is never shown, logged or written.

## Test

`uv run pytest desktop/models` asks no real service. The tests of the secret scan need [Betterleaks](https://github.com/betterleaks/betterleaks) 2.0.3, so set `$BETTERLEAKS` to the program. Download it from its release page, compare it with `checksums.txt` and keep it outside the repository.

## Ask the real models

Off campus, turn on the VT Campus VPN first. `$CREDENTIALS_DIRECTORY` holds the file `arc` with the campus key, and `hokieai` with the HokieAI key for the done judge. Without a key or the VPN a script prints "not run" and why. Plan no campus calls from January 11 to 15.

| Command, each after `uv run python -m` | What it asks |
|---|---|
| `hive_models.nine_calls --out nine.json` | The nine small calls |
| `hive_models.score_models --out FOLDER` | Every campus candidate, 56 calls. `--job decide` asks only for that job and writes down the time of each call |
| `hive_models.score_models --out FOLDER --job done_judge` | GPT-6 Sol (HokieAI calls it `gpt-6-sol-2`), 3 questions with two pictures each. This one costs money, and needs the address in `~/.config/hive/hokieai.json` |
| `hive_models.plan_goals --out FOLDER` | The picked planner, ten goals that need different orders, at most two questions each, and a silent model gets each one twice. `--checkout FOLDER` asks with the Executive of another checkout, to compare two prompts. `--runs 3` asks each goal three times, `--goal home` only that one |
| `hive_models.score_photos PHOTOS --out photos.json` | d3-mini, one call for each labeled photo |
| `hive_models.read_robot --betterleaks PROGRAM --place FOLDER` | Reads the AgileX Bunker code twice and compares the facts |

## What the clean copy cannot find

`clean_copy.py` hides what Betterleaks finds, every value beside a word such as password, pass, key or login, and the usual forms of a login. It hides too much rather than too little. A password stays readable when nothing around it says that it is one:

- a list or a call with neither a known name nor a word for a password, such as `{"lab", "x"}` or `Network("lab", "x")`
- words for a password in other languages than English, German (`Passwort`) and Chinese
- the text of a Wi-Fi QR code (`WIFI:S:lab;T:WPA;P:x;;`), a PIN, and what somebody types into `telnet`
- an HTML table with the word in its top line and the value in a later row
- a value that is hidden in one file and stands without a hint in another one, when it is shorter than 8 characters, has no digit, or looks like the name of a robot (`rover-01`), a file or a topic

Nothing warns about such a password.

`read_robot` is for public code only until it is decided whether a person looks through the clean copy first.

Files that are not plain text, UTF-16 too, and links are left out of the copy.

## Vision models, for after the demo

- **OmDet-Turbo and SAM 2.1-small:** what each can and cannot say stands in its card. Neither may say a color, that nothing is there, or that a step worked. The hash in a card is the one of `model.safetensors`; other weights need new measurements.
- **Gemini Robotics-ER 2** stays off until the people in the lab have agreed that pictures of them go to Google. Google's terms ask for the consent of everybody who can be seen. A slot for `cloud_perception` without `consent` is refused, and the tests check that no picture leaves then.
- **MapAnything** 1.1.3: load the weights `facebook/map-anything-apache` (Apache-2.0). The ones in its own examples, `facebook/map-anything`, are CC-BY-NC 4.0 and not for commercial use. Do not install the `[all]` extras.

## Built with

| Library | Version | License |
|---|---|---|
| [HTTPX](https://github.com/encode/httpx) | 0.29.0 | BSD-3-Clause |
| [jsonschema](https://github.com/python-jsonschema/jsonschema) | 4.26.0 | MIT |
| [Pydantic AI](https://github.com/pydantic/pydantic-ai), the slim package with OpenAI | 2.84.0 | MIT |
| [OpenAI Python](https://github.com/openai/openai-python), comes with it | 3.76.1 | Apache-2.0 |
| [HTTPX2](https://pypi.org/project/httpx2/), comes with OpenAI Python and Pydantic AI | 2.18.2 | BSD-3-Clause |
| [Betterleaks](https://github.com/betterleaks/betterleaks), a program of its own | 2.0.3 | MIT |
| [PyYAML](https://github.com/yaml/pyyaml), only in the tests | 6.0.5 | MIT |
