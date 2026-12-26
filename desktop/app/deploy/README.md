# Front door

Caddy gives the browser one address, `http://localhost:8780`, for the app and for every program on the Hive desktop.

| File | What it is |
|---|---|
| `Caddyfile` | the settings, for Caddy 2.11.9 (Apache-2.0) |
| `hive-caddy.service` | the systemd unit; a user unit, like every Hive service on the desktop |

Both are used where they lie, in the repository in `~/hive`.

**Not installed on the Hive desktop yet.** It ran on a laptop on 26 December 2026, with Caddy 2.11.9 and other folders than here.

In front of the play server of `desktop/app/dev`, on Windows:

- `caddy validate` passes. A foreign origin and another host name get 403.
- Each request reaches its own program with that program's address as `Host`.
- Six open tabs share one stream of each kind, and STOP ALL reaches all three gateways within 0.1 s, also with the map open.
- Two event streams stayed open for more than 10 minutes, and an answer that came after 4.5 minutes was not cut off.
- Lichtblick 1.32.1 loads under `/lichtblick/` and connects to the live map feed. Its 3D scene stayed empty, because the play server sends no 3D shapes.

As a systemd user unit in Ubuntu 24.04 (WSL), in front of the real Executive and pretend robots:

- Three whole missions were run by hand in the app, one of them with STOP ALL, a reload, a second tab and an Executive that was killed.
- The unit is back 1.6 s after a kill, and it stops in 1 s while event streams are open.

## Install

Do these steps only between missions, with the account that runs the Executive. Only the first one needs administrator rights.

1. `sudo mkdir -p /opt/hive/bin /opt/hive/www/app /opt/hive/www/lichtblick && sudo chown -R "$USER" /opt/hive`
2. Put the program `caddy` 2.11.9 at `/opt/hive/bin/caddy`.
3. Build the app in `desktop/app`: `npm ci`, then `npm run build`. Copy the content of `dist/` to `/opt/hive/www/app/`.
4. Unpack `lichtblick-web.tar.gz` of [Lichtblick 1.32.1](https://github.com/lichtblick-suite/lichtblick/releases/tag/v1.32.1) into `/opt/hive/www/lichtblick/`. Without it only the 3D view of the Map tab is missing.
5. Check the settings: `/opt/hive/bin/caddy validate --config ~/hive/desktop/app/deploy/Caddyfile --adapter caddyfile`.
6. Start it: `systemctl --user link ~/hive/desktop/app/deploy/hive-caddy.service`, then `systemctl --user enable --now hive-caddy`.

After a change of the Caddyfile: check it again, then `systemctl --user restart hive-caddy`.

The other programs start before this one. The names of their units are not all fixed. Add them to `After=` in the unit.

## Watch from a laptop

`ssh -L 8780:127.0.0.1:8780 <you>@<desktop>`, then open `http://localhost:8780` on the laptop.
Use the same port number on both sides. With another one the buttons of the app are refused. A laptop only watches. Robots are driven from the desktop.

## Checks on the desktop

None of these has been done on the desktop. Write the date and the result into the pull request.

- [ ] `caddy validate` passes.
- [ ] A foreign origin gets 403: `curl -i -H "Origin: http://example.com" http://localhost:8780/api/exec/health`
- [ ] Another host name gets 403: `curl -i -H "Host: example.com:8780" http://127.0.0.1:8780/`
- [ ] The Executive answers through the front door, and not with 421: `curl -i http://localhost:8780/api/exec/health`
- [ ] With one window open, the Executive counts one open app and takes a goal.
- [ ] STOP ALL reaches all three gateways at once with six tabs open and the map running. Do this first with the robots' motors off.
- [ ] An event stream stays open for 10 minutes: `curl -N http://localhost:8780/api/exec/events`
- [ ] A model test on the Models page that takes several minutes is not cut off.
- [ ] The Map tab shows Lichtblick under `/lichtblick/`.
- [ ] Caddy is back within two seconds after `systemctl --user kill -s KILL hive-caddy`, and the app connects again by itself.
