# Network and services

The settings that tie the desktop together: the front door ([Caddy](https://github.com/caddyserver/caddy) 2.11.9, Apache-2.0), one systemd service per program, the clock server (chrony), the Fast DDS profiles of the robots' domains and of the Hive bus, and the settings of the access point (OpenWrt 25.12).

- The app is at 127.0.0.1:8780. The front door sends each web address to its program.
- A laptop reaches it through an SSH tunnel to the desktop. Nothing is open to the campus network.
- Passwords and the network's name are not in this repository.
- Nothing for the robots' Wi-Fi is switched on before the university has agreed in writing.
