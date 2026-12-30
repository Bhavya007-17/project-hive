# Front door

Caddy gives the browser one address for the app and all programs: `http://localhost:8780`.

It isn't installed on the Hive computer yet. On a laptop it ran three whole missions with pretend robots.

- Settings: [Caddyfile](Caddyfile), for Caddy 2.11.9
- Service: [hive-caddy.service](hive-caddy.service)
- Watch from a laptop: `ssh -L 8780:127.0.0.1:8780 <you>@<desktop>`, then open `http://localhost:8780`. Use the same port on both sides. A laptop only watches, robots are driven from the desktop

<details>
<summary>Install it</summary>

The repository lies in `~/hive`. Do these steps only between missions, with the account that runs the Executive. Only the first one needs administrator rights.

1. `sudo mkdir -p /opt/hive/bin /opt/hive/www/app /opt/hive/www/lichtblick && sudo chown -R "$USER" /opt/hive`
2. Put the program `caddy` 2.11.9 at `/opt/hive/bin/caddy`.
3. Build the app in `desktop/app`: `npm ci`, then `npm run build`. Copy the content of `dist/` to `/opt/hive/www/app/`.
4. Unpack `lichtblick-web.tar.gz` of [Lichtblick 1.32.1](https://github.com/lichtblick-suite/lichtblick/releases/tag/v1.32.1) into `/opt/hive/www/lichtblick/`. Without it only the 3D view of the Map tab is missing.
5. Check the settings: `/opt/hive/bin/caddy validate --config ~/hive/desktop/app/deploy/Caddyfile --adapter caddyfile`.
6. Start it: `systemctl --user link ~/hive/desktop/app/deploy/hive-caddy.service`, then `systemctl --user enable --now hive-caddy`.

After a change of the Caddyfile: check it again, then `systemctl --user restart hive-caddy`.

The other programs start before this one. The names of their units are not all fixed. Add them to `After=` in the unit.

</details>

<details>
<summary>Check it on the Hive computer</summary>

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

</details>
