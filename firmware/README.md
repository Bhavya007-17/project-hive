# Firmware

Code for the small controllers on the robots.

**Nobody writes firmware yet, because the boards aren't here.** Until January 19 we plan it: what each board has to do, which open firmware we start from, and what's left to write. The code in the folders is just a frame that builds.

| Folder | Board | What it does |
|---|---|---|
| [`wheels/`](wheels/) | Raspberry Pi Pico 2 | Turns speed commands into wheel speeds on the rover and the mule, reads the encoders, brakes and latches when something is wrong |
| [`gimbal/`](gimbal/) | Raspberry Pi Pico 2 | Keeps the drone's down camera level and reports its real angle |

The rover's arm needs no firmware of ours. Each servo of the SO-ARM-102 has its own controller.

The drone's flight controller runs PX4 without changes of ours. Its settings are in [`../robots/drone/`](../robots/drone/).

## Rules

- PlatformIO builds every folder: `pio run` for the board, `pio test -e native` for the tests on your laptop.
- Keep the logic (control loops, limits, latches) in plain C++ without board calls, so the tests run on a laptop.
- Every pin is in one file, `include/pins.h`. The wiring drawing says the same.
- No motion after power-up. The board starts stopped and waits for a command to arm.
- When commands stop, the motors stop. The time limit is in the README of the folder.
- Nobody flashes a board that sits in a robot without a person beside it who knows that robot.
