# App

One page in the browser to run Hive: Mission, Fleet, Map, Composer and Models, with STOP ALL on every tab.
STOP ALL (or the Escape key) is a software stop. It does not replace the physical stop of a robot.

## Start it without robots

You need Node 22.12 or newer. The play server takes the place of all services and plays the mission in `../../contracts/mission/`.
It has no robot, no AI model and no camera, so nothing it shows is evidence that a robot works.

```
npm ci
npm run play
npm run dev
```

Run the last two in two windows, then open http://localhost:5173. Type any goal: the server always plays the same mission,
and waits where a person has to act.

Useful options (put `--` before them):

```
npm run play -- --help                            all options and all cases
npm run play -- --case grip-fails                 play one of the cases that go wrong
npm run play -- --at 1000 --speed 1               begin at second 1000, in real time
npm run play -- --onboarding calibrating          open the Composer in the middle of a run
npm run play -- --models vpn-off                  the Models page with the VPN off (also wrong-key, no-key, planner-fails)
```

## Test and build

```
npm test                                          all tests, about 50 s
npx vitest run src/fleet                          the tests of one folder
npm run build                                     writes dist/
```

After a build the play server also serves the app itself, at http://127.0.0.1:8780.
On the Hive desktop, Caddy serves `dist/`. Its settings are in `deploy/`.

## Folders

| Folder | What is in it |
|---|---|
| `src/shell` | header, tabs, name, alerts |
| `src/stop` | STOP ALL. It sends to the three gateways itself and needs no other service. |
| `src/mission`, `src/live` | the goal, the plan and its approval; the running mission |
| `src/fleet`, `src/manual` | robot status, re-arm; driving by hand |
| `src/map` | what the robots have seen |
| `src/composer`, `src/calibrate` | adding a robot; its tests and the final approval |
| `src/models` | which AI model does which job |
| `src/api` | all requests, streams and shared state. No other folder talks to a service. |
| `src/ui` | buttons, cards and texts that every tab uses |
| `src/e2e` | one test per tab that acts like a person, with the play server |
| `dev` | the play server and the test harness |

Messages, addresses and the words of all lists come from `../../contracts/`. Change them there, never here.
The app never shows or takes a key. Keys are set on the desktop.
