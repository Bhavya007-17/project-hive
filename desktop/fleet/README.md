# Fleet status

A small web service that tells the app how each robot is: driving mode, latch, age of the link, battery, and which sensor went silent. It reads the gateways. It has no address that commands a robot.

- **Address:** 127.0.0.1:8787, `GET /api/fleet` and the event stream `GET /api/fleet/events`.
- **Pages:** `fleet_status` and `gateway_state` in [`../../contracts/gateway/`](../../contracts/gateway/).
- **Starts from:** [FastAPI](https://github.com/fastapi/fastapi) 0.168.4 (MIT) on [Starlette](https://github.com/Kludex/starlette) 1.11.2 (BSD-3-Clause) and [Uvicorn](https://github.com/Kludex/uvicorn) 0.58.0 (BSD-3-Clause), [HTTPX](https://github.com/encode/httpx) 0.29.0 (BSD-3-Clause).

## Test

`uv run pytest desktop/fleet`. The tests start small fake gateways that play the examples of the shared pages.
