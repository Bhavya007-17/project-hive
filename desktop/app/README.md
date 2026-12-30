# Hive app

You talk to the robots here: one page in the browser, with STOP ALL on every tab.

- Flowchart: [Hive app](https://bhavya007-17.github.io/project-hive/#software/app)
- Test: `npm test`, or one folder: `npx vitest run src/fleet`
- Built and tested without robots so far

## Try it on your laptop

```
npm ci
npm run play
npm run dev
```

Run the last two in two windows, open http://localhost:5173 and type any goal. The robots are pretend, you need no key.

- Something goes wrong on purpose: `npm run play -- --case grip-fails`
- The Models page with the VPN off: `npm run play -- --models vpn-off` (also `wrong-key`, `no-key`, `planner-fails`)
- All options: `npm run play -- --help`

Rules:

- STOP ALL is a software stop. It doesn't replace the red button on a robot
- Messages and word lists come from [contracts](../../contracts). Change them there, never here
- The app never shows or takes a key

<details>
<summary>Which folder does what</summary>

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

</details>

On the Hive computer: [deploy](deploy)
