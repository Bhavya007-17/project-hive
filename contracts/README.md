# The shared pages of Hive

These pages say exactly what Hive's programs send to each other and which files they share: every message, file, topic, route and closed list. They are the interface between the parts: two people who build on both sides of a page do not need to talk about it. They are still drafts. If a page is wrong or something is missing, open an issue with the title "Page change: …"; the project lead decides, and both sides change together.

## Folders

One folder per part. Only that part's author writes in it.

| Folder | What it holds |
|---|---|
| `package/` | The robot's package: description, skill cards, stream cards, limits, remote-control list, join record, one example per robot |
| `onboarding/` | The Composer service's routes, its runs, test results, review, gap report, approval, drift report |
| `perception/` | The questions to shared perception and their answers, observations, coverage, plans, mission folder |
| `executive/` | Goal, status, hand-up, proof, plan, grants, heartbeat, mission log, checks, margins, reason codes |
| `gateway/` | Each gateway's routes and state feed, stop and latch, calibration steps, the topics of each robot, the fleet service |
| `mission/` | The red-box mission played through as messages |
| `ros/` | The ROS 2 package `hive_interfaces`, built from the messages and services of the other folders |

`start-values.json` holds first values for numbers we chose ourselves, each with its reason.

In each folder:

- `<name>.schema.json`: one message or one file, as JSON Schema 2020-12.
- `lists.json`: the closed lists this part owns.
- `routes.json`: the HTTP routes this part serves.
- `topics.json`: the ROS 2 topics and services this part owns.
- `msg/<Name>.msg`, `srv/<Name>.srv`: ROS 2 definitions of package `hive_interfaces`.
- `examples/<name>--<case>.json`: examples that must pass. `examples/bad/<name>--<case>.json`: examples that must be refused, each with one mistake.

`blocks.json` names the blocks of the software flowchart that send and read the pages.

Check everything with `node tools/check-contracts.mjs` (first time: `npm ci --prefix tools`). It must end with `0 errors`.

## Labels

Every field, list value, route and topic carries one label:

- `decided`: the lead decided it, or it stands in the report of a decided region without a doubt mark.
- `draft`: a research track or report wrote it, and nobody has ruled on it.
- `proposed`: this review made it up to close a hole. The builders on both sides must agree.

`src` names the research file and line, for example `07-executive/report.md:753`. The research files are not in this repository; ask the project lead when you need one. A proposed entry says in `why` what it is based on.

## Names

| Thing | Form | Example | Label |
|---|---|---|---|
| Robot id, in every message, file and web address | type, hyphen, number | `rover-01`, `mule-01`, `drone-01` | decided |
| The same robot in ROS 2 names | underscore instead of the hyphen | namespace `/rover_01`, frames `rover_01/…` | decided |
| Part of a robot | robot id, slash, part | `rover-01/gripper`, `mule-01/deck` | proposed: the drafts wrote `rover/gripper` and `mule/deck` |
| Object | kind, underscore, number | `box_17` | draft. Shared perception gives the number and never uses it twice in a mission |
| Zone | words with underscores | `home_base`, `home_base.slot_rover` | draft |
| Mission, plan version, task, handoff | `m` + number, a whole number, `t` + number, `h` + number | `m12`, `3`, `t4`, `h1` | draft |
| Attempt | mission, plan version, task, try | `m12.r3.t4.a1` | draft. One name for it everywhere: `attempt_id`. The older draft's `goal_id` held the same value and goes away |
| Observation | `o` + its place in the mission's log | `o8841` | proposed |
| World version | the place of the newest log entry an answer has read | `store_version: 8841` | draft |
| Grant | resource, hyphen, number | `motion-57` | proposed: the draft's `motion#57` cannot stand in a web address, where `#` cuts the rest off |
| Key that makes a repeated call harmless | made by the caller, never used twice | `stop_id`, `cancel_id`, `answer_id` | draft |
| Call to a model | who asked, dot, `c` + number | `rover-01.c57` | proposed |
| Message | `hive.` + name + `/v` + number | `hive.goal/v1` | draft |
| Hive's own topics on the desktop bus | `/hive/<namespace>/…`, `/hive/world/…`, `/hive/executive/…` | `/hive/rover_01/cmd_vel_agent` | decided |
| A robot's topics on the desktop bus | `/<namespace>/…` | `/mule_01/scan` | decided |
| Field | lower case with underscores, the unit at the end | `speed_mps`, `age_s`, `bound_s` | proposed |

## Frames

- The common frame is `hive`. Its origin is the home base (decided). Every mission builds a fresh map, so every pose in `hive` also names its `map_session`.
- Each robot has `<namespace>/odom` and `<namespace>/base_link`. The program that keeps the frames together owns `hive` to `<namespace>/odom`. The robot owns the rest.
- Right-handed, x forward, y left, z up, as ROS 2 does.

## Units and numbers

- SI units: metres, radians, seconds, kilograms, volts, amperes, newtons. No degrees, no millimetres and no percent inside a message. A share is a number from 0 to 1.
- A ground pose is `x_m, y_m, yaw_rad`. A flying pose adds `z_m`. An uncertainty is one standard deviation, with `sigma_` in the name.

## Time

- A moment is a number of seconds since 1 January 1970, UTC, with decimals (proposed). ROS 2 messages use `builtin_interfaces/Time`.
- `captured_at` is when the sensor took the data. `stored_at` is when Hive stored it. Proof always uses `captured_at`.
- A lease or a deadline that programs on the desktop compare ends at `…_mono_s`: seconds of the desktop's steady clock, which never jumps.

## Messages

- Every JSON message starts with `schema`, for example `"schema": "hive.goal/v1"`. Two answers of the Executive have none: `view_answer` and `exec_error`.
- No field that the schema does not name.
- A value nobody knows is the word `unknown` where the reader must act on it (`e_stop: "unknown"`). Otherwise the field is left out. `null` is not used.
- A refusal is an answer too: a reason code from the list, plus one plain sentence.
- One closed list has one owner. Others point to it by name and do not copy it.

| Owner | Lists |
|---|---|
| `package/` | skills, motion classes, stream kinds, skill states, limit quantities, gap kinds |
| `onboarding/` | robot states, run states, test kinds, test results |
| `perception/` | belief states, observation kinds, properties, relations, zone types, pose purposes, camera kinds, plan kinds |
| `executive/` | attempt states, task kinds, reason codes, recovery classes, checks, provers, margins, shared resources, reasons to suspend, log events, model jobs |
| `gateway/` | latch causes, link states, clock states, control modes, stop states |

Shapes that several parts use have one owner too. Point to them with `$ref`, and do not copy them:

| Shape | Owner | What it is |
|---|---|---|
| `hive.pose/v1` | `perception/` | A pose in the common frame, with its map session and uncertainty |
| `hive.check/v1` | `executive/` | One check with its arguments, who proves it and how fresh the proof must be |
| `hive.evidence/v1` | `executive/` | What a proof rests on: observation, picture, time, who saw it |
| `hive.model_check/v1` | `executive/` | How a model did in its fixed test steps |
| `hive.source/v1` | `package/` | Where a value comes from: code line, live reading, measurement or stated margin |

A field without a reader goes away. The description of a field says what it is and who uses it, in one or two short sentences.

## How a schema file names itself and others

- `"$id": "https://hive.local/hive.goal/v1"`: the fixed prefix `https://hive.local/` and the message's name. It is only a name, nothing is fetched from there. `"$schema": "https://json-schema.org/draft/2020-12/schema"`.
- `"$ref": "/hive.pose/v1"`: a shape from another file, always with the slash in front. `"$ref": "#/$defs/step"`: a shape in the same file.
- Inside a message, and in `routes.json`, `topics.json` and the mission, the name stands alone: `hive.goal/v1`.
- The first field of a message is `schema`, with `"const"` set to its name. A shape that only stands inside other messages (for example pose, check, evidence, source, hand_up, gap) has no `schema` field.

## Extra keys in a schema file

- `x-from`, `x-to`: the blocks of the flowchart that send and read it.
- `x-carrier`: what carries it, for example `PUT /v1/attempts/{attempt_id}` or a file path.
- `x-label`, `x-src`, `x-why`: on the file and on every field.
- `x-list`: the closed list a text field must use, as `owner:list`, for example `executive:attempt_state`.

## The mission as messages

`mission/mission.jsonl` has one message per line, in order:

```json
{"n": 1, "t": 0.0, "step": "mission.goal", "from": "app.mission", "to": "executive.goal", "carrier": "POST /api/exec/missions", "schema": "hive.mission_request/v1", "body": {}, "note": "one plain sentence"}
```

`t` is seconds since the start. `step` is a block of the flowchart's mission area. `carrier` is a route, topic, service or file from the pages. The values in it are examples, not measurements.

`mission/cases.json` holds the cases in which something goes wrong. Each case leaves the good mission after its line number `after` and goes on with its own `lines`, which look the same but have no `n`:

```json
{"id": "stop-all", "title": "STOP ALL while the mule docks", "what": "what goes wrong", "ends": "how it ends", "after": 214, "blocks": ["safety.stop-all"], "lines": []}
```

`tools/check-contracts.mjs` plays the mission and every case. It checks each message against its page, and the order: a goal needs an approved plan, a move needs the right to move, a suspend raises the mission epoch, and a task is done only after its proof. A builder can feed the same lines to a program as a test.

## Using the pages in code

Every program checks every message it receives against the page itself. Models made from the pages (with `datamodel-code-generator` for Python or `json-schema-to-typescript` for the app) help while writing code, because the editor then knows the fields. They do not replace the check: they skip the `if … then` rules and let some bad messages through.

- **Python:** `hive_common.pages` in [`desktop/common/`](../desktop/common/) does it: `check(message)` raises an error with the first thing that is wrong. It uses `jsonschema` 4.26.0 (MIT). It takes under 1 ms for a message and about 11 ms for a whole robot package on a laptop.
- **TypeScript and Node:** Ajv 8.20.0 (MIT), used the same way in `tools/check-contracts.mjs`.
- **The digest of a plan:** SHA-256 over the plan without its `digest` field, written as canonical JSON (RFC 8785). Python: `hive_common.plans.digest`, with `rfc8785` 0.1.4 (Apache-2.0). TypeScript: `canonicalize` 5.1.0 (Apache-2.0). Python's own `json.dumps` with sorted keys gives another digest for a value such as `1.0`.

```python
from hive_common import pages

pages.check(message)              # raises pages.BadMessage with the first error
pages.errors(message)             # all errors as a list, empty when the message is fine
pages.values('executive:reason_code')   # the words of a closed list
```

A program refuses a message that does not fit, answers with the first error, and logs it. It never repairs a message.
