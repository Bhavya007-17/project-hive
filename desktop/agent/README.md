# Agent

The robot's brain. One process per robot. It takes one task from the Executive, decides each step with an AI model, and reports what really happened.

- **Address:** 127.0.0.1:8801 rover, 8802 mule, 8803 drone.
- **Pages:** [`../../contracts/executive/`](../../contracts/executive/): `goal`, `grant`, `heartbeat`, `evidence`, `proof`, `bye` and the routes that begin with `/v1/`.
- **Starts from:** [Pydantic AI](https://github.com/pydantic/pydantic-ai) 2.84.0 (MIT) for the typed answer of the model, [FastAPI](https://github.com/fastapi/fastapi) 0.168.4 (MIT) for the addresses, on [Starlette](https://github.com/Kludex/starlette) 1.11.2 (BSD-3-Clause) and [Uvicorn](https://github.com/Kludex/uvicorn) 0.58.0 (BSD-3-Clause). [HTTPX](https://github.com/encode/httpx) 0.29.0 (BSD-3-Clause) for calls and tests.

## Rules

- A sent command is not a result. Each step ends with a look at fresh sensor data.
- When the model gives no answer for three minutes, the robot holds.
- The reason of a failure is one of the codes in `contracts/executive/lists.json`. No free text in its place.
- Keep the input and the answer of every model call. That is how a wrong decision is explained later.

## Test

`uv run pytest desktop/agent`. The tests use a scripted model and a scripted robot, so they need no key and no robot.
